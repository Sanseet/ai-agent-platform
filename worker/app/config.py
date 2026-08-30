import os


class Settings:
    MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "agent_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "agent_pass")
    MYSQL_DB = os.getenv("MYSQL_DB", "agent_platform")

    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
    MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp-tool-server:9000/mcp/")
    RQ_QUEUE_NAME = os.getenv("RQ_QUEUE_NAME", "reports")


settings = Settings()
