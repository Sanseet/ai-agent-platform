import os


class Settings:
    MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "agent_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "agent_pass")
    MYSQL_DB = os.getenv("MYSQL_DB", "agent_platform")

    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

    MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp-tool-server:9000/mcp/")

    AGENT_MODE = os.getenv("AGENT_MODE", "rule_based")

    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic")

    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-5-20250929")

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "30"))

    MAX_AGENT_STEPS = int(os.getenv("MAX_AGENT_STEPS", "3"))


settings = Settings()


def llm_configured() -> bool:
    if settings.AGENT_MODE != "llm":
        return False
    if settings.LLM_PROVIDER == "groq":
        return bool(settings.GROQ_API_KEY)
    return bool(settings.ANTHROPIC_API_KEY)
