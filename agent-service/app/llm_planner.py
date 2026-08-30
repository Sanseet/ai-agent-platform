"""LLM-driven tool selection AND chaining, used when AGENT_MODE=llm.

This is the "real" agent path, and it does genuine multi-step
orchestration: the model sees the MCP tool schemas (discovered at
runtime via `list_tools()` -- never hand-written here), picks a tool,
sees that tool's result, and decides for itself whether it needs another
tool call before it can answer.

Two providers are supported, because Anthropic's API generally needs
billing configured, and Groq has a genuine free tier -- the practical
way to actually run this mode without paying for anything. They are NOT
just a swapped base URL: Claude's tool-use API and the OpenAI-compatible
format Groq speaks use different wire formats for tool calls (Claude:
`tool_use`/`tool_result` content blocks; Groq/OpenAI-style:
`tool_calls` on the message plus `role: "tool"` messages), so each gets
its own loop below. `run_agent_loop` is the one entry point `agent.py`
calls; it dispatches to whichever provider is configured.
"""
from __future__ import annotations

import json

from app.config import settings
from app.models import ToolStep
from app.tool_executor import call_tool_cached

_SYSTEM_PROMPT = (
    "You are the tool-using layer of a backend agent. Use the available "
    "tools to answer the user's request as accurately as possible. Call a "
    "tool whenever you need data you don't already have -- including "
    "calling a second tool if the first tool's result implies you need "
    "more information to give a complete answer (for example: looking up "
    "an order's status, then checking policy docs to say whether that "
    "status means it's refundable). Once you have enough information, "
    "respond with a plain-text final answer and do not call any more tools."
)


async def run_agent_loop(
    user_query: str, mcp_tools: list[dict], max_steps: int = 3
) -> tuple[list[ToolStep], list[bool], str]:
    """Returns (steps, cache_hits, final_answer) -- the same shape
    `agent._run_rule_based` returns, so `agent.handle_query` can treat
    both strategies identically regardless of which LLM ran it."""
    if settings.LLM_PROVIDER == "groq":
        return await _run_groq_loop(user_query, mcp_tools, max_steps)
    return await _run_anthropic_loop(user_query, mcp_tools, max_steps)


# --- Anthropic (Claude tool-use) ---

_anthropic_client = None


def _get_anthropic_client():
    global _anthropic_client
    if _anthropic_client is None:
        from anthropic import Anthropic

        _anthropic_client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    return _anthropic_client


def _mcp_tools_to_anthropic_format(mcp_tools: list[dict]) -> list[dict]:
    return [
        {"name": t["name"], "description": t["description"], "input_schema": t["input_schema"]}
        for t in mcp_tools
    ]


async def _run_anthropic_loop(
    user_query: str, mcp_tools: list[dict], max_steps: int
) -> tuple[list[ToolStep], list[bool], str]:
    claude_tools = _mcp_tools_to_anthropic_format(mcp_tools)
    messages: list[dict] = [{"role": "user", "content": user_query}]
    steps: list[ToolStep] = []
    cache_hits: list[bool] = []

    for _ in range(max_steps):
        response = _get_anthropic_client().messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=512,
            system=_SYSTEM_PROMPT,
            tools=claude_tools,
            messages=messages,
        )

        tool_use_blocks = [block for block in response.content if block.type == "tool_use"]

        if not tool_use_blocks:
            text_blocks = [block.text for block in response.content if block.type == "text"]
            final_answer = " ".join(text_blocks).strip()
            return steps, cache_hits, final_answer or "I wasn't able to determine an answer."

        messages.append({"role": "assistant", "content": response.content})
        tool_result_blocks = []
        for block in tool_use_blocks:
            result_dict, hit = await call_tool_cached(block.name, block.input)
            steps.append(ToolStep(tool_name=block.name, arguments=block.input, result=result_dict))
            cache_hits.append(hit)
            tool_result_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": [{"type": "text", "text": str(result_dict)}],
                }
            )
        messages.append({"role": "user", "content": tool_result_blocks})

    return steps, cache_hits, _max_steps_message(max_steps, steps)


# --- Groq (OpenAI-compatible chat completions) ---

_groq_client = None


def _get_groq_client():
    global _groq_client
    if _groq_client is None:
        from groq import Groq

        _groq_client = Groq(api_key=settings.GROQ_API_KEY)
    return _groq_client


def _mcp_tools_to_openai_format(mcp_tools: list[dict]) -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["input_schema"],
            },
        }
        for t in mcp_tools
    ]


async def _run_groq_loop(
    user_query: str, mcp_tools: list[dict], max_steps: int
) -> tuple[list[ToolStep], list[bool], str]:
    openai_tools = _mcp_tools_to_openai_format(mcp_tools)
    messages: list[dict] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]
    steps: list[ToolStep] = []
    cache_hits: list[bool] = []

    for _ in range(max_steps):
        response = _get_groq_client().chat.completions.create(
            model=settings.GROQ_MODEL,
            max_tokens=512,
            tools=openai_tools,
            messages=messages,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return steps, cache_hits, (message.content or "").strip() or "I wasn't able to determine an answer."

        # The assistant message with tool_calls must be replayed back
        # verbatim before the tool results, or the API rejects the
        # follow-up turn.
        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [tc.model_dump() for tc in message.tool_calls],
            }
        )
        for tool_call in message.tool_calls:
            arguments = json.loads(tool_call.function.arguments)
            result_dict, hit = await call_tool_cached(tool_call.function.name, arguments)
            steps.append(ToolStep(tool_name=tool_call.function.name, arguments=arguments, result=result_dict))
            cache_hits.append(hit)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result_dict),
                }
            )

    return steps, cache_hits, _max_steps_message(max_steps, steps)


def _max_steps_message(max_steps: int, steps: list[ToolStep]) -> str:
    return (
        f"Reached the {max_steps}-tool-call limit without a final answer. "
        f"Last tool called: {steps[-1].tool_name if steps else 'none'}."
    )
