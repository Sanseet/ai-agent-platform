# Resume bullets & interview prep

## Resume bullet points

Pick 2-4 depending on space; don't use all of them, they overlap.

- Designed and built a multi-service AI agent platform (Python, FastAPI)
  where an agent selects and invokes tools over the **Model Context
  Protocol (MCP)**, using the official MCP SDK with a streamable-HTTP
  transport for a persistent, network-accessible tool server.
- Implemented a Database Tool exposing only whitelisted, parameterized
  operations to the agent/LLM (no raw SQL execution), backed by MySQL
  with pooled connections via SQLAlchemy.
- Built dual tool-selection strategies — a deterministic rule-based
  router and an LLM-driven planner using Claude's tool-use API against
  MCP-discovered tool schemas — letting the same agent pipeline run with
  or without an LLM API key.
- Implemented genuine multi-step tool orchestration: the agent calls a
  tool, inspects the result, and decides whether another tool call is
  needed before answering (e.g. an order-refund-eligibility query chains
  a database lookup into a policy search, where the second call's
  arguments depend on the first call's result) — both in a hand-written
  deterministic chain and via Claude's native multi-turn tool loop, each
  capped at a configurable max step count.
- Added Redis-backed response caching and a fixed-window rate limiter at
  an API gateway layer, with deliberate cache-key rules to avoid serving
  stale order data.
- Implemented asynchronous background job processing (Redis Queue) for
  a long-running report generation flow, with a poll-based status API
  backed by MySQL.
- Containerized a 6-service platform (gateway, agent, MCP tool server,
  worker, MySQL, Redis) with Docker Compose and service health checks;
  wrote 35 automated tests across services using in-memory SQLite and
  fakeredis, requiring no live infrastructure to run.

## Likely Cisco interview questions (Software Engineer – AI Software & Platform)

### On MCP specifically
**Q: Why MCP instead of just building a REST API for your tools?**
A: MCP standardizes tool *discovery* as well as invocation — a client
can call `list_tools()` and get names, descriptions, and JSON schemas at
runtime, then hand that directly to an LLM's tool-use API. With a custom
REST API, that schema-to-LLM-tool mapping has to be hand-maintained
separately from the API itself and goes stale. It also means any other
MCP-compatible client (Claude Desktop, another agent) can use the same
tool server without custom integration code.

**Q: Why streamable-HTTP transport instead of stdio?**
A: stdio is built for a client spawning the server as a local
subprocess — the right fit for something like Claude Desktop launching a
tool on your machine. This project's tool server needs to be its own
long-lived, independently deployable/scalable service that multiple
other services (agent-service, worker) call over the network, so it
needed a network transport, not a subprocess-per-client model.

**Q: Walk me through what happens on a single tool call, protocol-level.**
A: The client opens a streamable-HTTP connection, sends an `initialize`
request, gets back server capabilities, then sends a `CallToolRequest`
with the tool name and JSON arguments. The server dispatches to the
Python function registered via `@mcp.tool()`, and the return value comes
back as a `CallToolResult` — for a dict-returning function, one text
content block containing JSON.

### On the agent / tool selection
**Q: How does the agent decide which tool to call?**
A: Two interchangeable strategies behind one interface. The default is
a rule-based router (regex/keyword matching) — deterministic, testable,
and needs no external API. The alternate mode hands the MCP-discovered
tool schemas to Claude's tool-use API and lets the model pick. I'd
explain the tradeoff honestly: for this project's narrow, well-defined
domain, the rule-based router gets most queries right too — the LLM
router earns its cost more clearly as the tool surface grows or queries
get more ambiguous.

**Q: How would you extend this to a multi-step agent (call one tool,
then decide to call another based on the result)?**
A: It already does, for the query shapes that need it. "Is order 4
eligible for a refund?" can't be answered from one tool — it needs the
order's current status AND the relevant policy text, and *which* policy
question to ask depends on what the status turned out to be. Two
implementations exist side by side: a hand-written deterministic chain
(`agent._run_eligibility_chain` — call the DB tool, branch on the
status, call the search tool, synthesize) for the rule-based mode, and
Claude's own native multi-turn tool loop for the LLM mode, where the
model decides for itself whether it needs another tool call after
seeing each result. Both are capped at `MAX_AGENT_STEPS` so neither can
loop forever. The honest tradeoff between them: the rule-based chain
only covers the one query shape I wrote it for; the LLM loop
generalizes to chains nobody hand-coded, at the cost of an API call per
step and non-determinism.

**Q: Why cap the LLM's tool loop instead of letting it run until it's
done?**
A: Without a hard cap, a model that keeps deciding "I need one more
piece of information" before it's confident has no built-in stopping
condition — that's a real, observed failure mode in tool-using agents,
not a hypothetical. `MAX_AGENT_STEPS` (default 3) bounds worst-case
latency and API cost per request, and if the cap is hit the loop
returns what it has plus which tool it last called, rather than hanging
or erroring silently.

**Q: Why does the project support two LLM providers instead of just
Claude?**
A: Practicality — Anthropic's API generally needs billing configured,
and I wanted this project actually runnable and demoable end-to-end
without anyone paying for anything, including whoever's evaluating it.
Groq has a genuine free tier with no credit card. The more interesting
engineering point is what it *cost* to support both: Claude's tool-use
API and Groq's OpenAI-compatible chat completions API use different
wire formats for tool calls — Claude wraps them in `tool_use`/
`tool_result` content blocks inside `messages`, while Groq/OpenAI-style
puts a `tool_calls` array on the assistant message and expects
`role: "tool"` reply messages keyed by `tool_call_id`. So `llm_planner.py`
has two separate loop implementations behind one `run_agent_loop`
entry point, not one loop with a swapped base URL. That's a fair
representation of the actual LLM landscape: "provider-agnostic" tool
calling isn't free, because the protocol isn't standardized across
vendors the way, say, MCP standardizes tool discovery.

### On data / correctness
**Q: How do you prevent the LLM from doing something dangerous with the
database?**
A: The Database Tool doesn't accept SQL at all — it exposes three fixed
operations (`get_customer_orders`, `get_order_status`,
`get_sales_summary`), each with its own parameterized query. The LLM (or
the rule-based router) can only pick an operation and fill in typed
arguments; it never sees or writes raw SQL, so there's no SQL-injection
or arbitrary-query surface to exploit via prompt injection.

**Q: Why didn't you cache order lookups?**
A: `cache.py`'s `CACHEABLE_TOOLS` explicitly excludes them. Order status
changes (pending → shipped → delivered) and a customer seeing a stale
cached status is a worse failure mode than the small latency win from
caching it — the knowledge-base search and system metrics tools don't
have that problem, so only those get cached.

### On async processing
**Q: Why is report generation async instead of synchronous?**
A: It's the one operation that plausibly does more work than a single
fast lookup — scanning more rows, potentially hitting multiple tools
later. Enqueue-now / poll-for-result is the standard shape for that,
versus holding an HTTP connection open. It also demonstrates the
project's async-processing requirement honestly, on the one part of the
system where "background job" is actually the right model, rather than
forcing every endpoint through a queue for the sake of using one.

**Q: Why RQ over Celery?**
A: RQ only needs Redis (already used for caching) and a worker process.
Celery needs a broker, optionally a separate result backend, and worker
pool configuration — real complexity that buys you things (multiple
broker backends, more sophisticated retry/routing) this project's scale
doesn't need. I'd revisit that choice if the project needed scheduled/
periodic tasks or multiple queues with different priorities.

### On architecture / scope
**Q: Why microservices instead of one FastAPI app?**
A: Mainly to genuinely demonstrate the requirement, and because the
pieces have different concerns and scaling shapes: the MCP tool server
does I/O-bound MySQL/CPU work and might be called by more than one
client someday; the worker is a background process with no HTTP surface
at all; the gateway's only job is auth/rate-limiting and could change
independently of agent logic. I'd be upfront that at this traffic scale
a single service would also work fine — the split is there to show the
pattern, not because one service was actually a bottleneck.

**Q: What would you change for production scale?**
A: In order of likely impact: pool/reuse MCP client sessions instead of
opening one per call; move from a fixed-window to a sliding-window rate
limiter; add retries/backoff around the MySQL and MCP calls; replace the
single shared API key with per-client keys or OAuth2; and actually load
test before claiming any latency numbers — right now `latency_ms` is
logged per-request but never aggregated under load.

**Q: What was the hardest bug you hit?**
A: `from __future__ import annotations` in the MCP server file silently
turned every parameter annotation into a string (PEP 563), which broke
FastMCP's tool registration with a confusing `issubclass() arg 1 must be
a class` error — nothing about the error message pointed at the future
import. Traced it by reproducing the registration in isolation, removing
imports one at a time until the failure disappeared, which pointed at
the future-annotations line specifically. Fixed by removing it from that
one file only.

**Q: Tell me about a bug you hit deploying this, not developing it.**
A: MySQL 8's default auth plugin, `caching_sha2_password`, needs RSA key
exchange, which needs the `cryptography` package — and `pymysql`
doesn't declare it as a hard dependency since it's only needed for that
one auth method. So the container built and started fine, health checks
passed, but any request touching MySQL threw a 500 with
`RuntimeError: 'cryptography' package is required for ... caching_sha2_
password auth`. The fact that search, caching, and metrics all worked
normally is what told me it was scoped to MySQL auth specifically, not
a broader networking or container issue — a useful diagnostic instinct:
when a class of endpoints fails and a different class doesn't, the
shared thing between the failing ones is usually the answer. Fixed by
adding `cryptography` to the three services that actually open a MySQL
connection.
