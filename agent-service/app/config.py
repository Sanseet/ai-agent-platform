import os


class Settings:
    MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "agent_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "agent_pass")
    MYSQL_DB = os.getenv("MYSQL_DB", "agent_platform")

    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

    MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp-tool-server:9000/mcp/")

    # "rule_based" needs no API key and is fully deterministic -- good default
    # so the project runs out of the box. "llm" hands tool selection (and
    # chaining) to an actual model, which is the more impressive demo but
    # costs API calls and needs a provider configured below.
    AGENT_MODE = os.getenv("AGENT_MODE", "rule_based")

    # Which LLM backs "llm" mode. Two options, both using their native
    # tool-use API rather than a framework in between:
    #   - "anthropic": Claude's tool-use API. Needs ANTHROPIC_API_KEY,
    #     which generally requires billing set up.
    #   - "groq": Groq's OpenAI-compatible chat completions API, running
    #     open-weight models (Llama 3.3 70B by default). Has a genuine
    #     free tier with no credit card -- the practical way to actually
    #     run and demo llm mode without paying for anything.
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")

    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929")

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "30"))

    # Hard cap on tool calls per query, both in rule-based chains and the
    # LLM's own multi-turn tool loop. Exists specifically to prevent an
    # agent (especially the LLM-driven one) from looping indefinitely if
    # it keeps deciding "one more tool call" without converging.
    MAX_AGENT_STEPS = int(os.getenv("MAX_AGENT_STEPS", "3"))


settings = Settings()


def llm_configured() -> bool:
    """True if AGENT_MODE=llm has what it needs to actually run --
    checked once here rather than duplicating the provider/key logic
    everywhere that needs to decide rule_based vs. llm."""
    if settings.AGENT_MODE != "llm":
        return False
    if settings.LLM_PROVIDER == "groq":
        return bool(settings.GROQ_API_KEY)
    return bool(settings.ANTHROPIC_API_KEY)
