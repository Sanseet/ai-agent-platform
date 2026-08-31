import os


class Settings:
    

    MYSQL_HOST = os.getenv("MYSQL_HOST", "mysql")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "agent_user")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "agent_pass")
    MYSQL_DB = os.getenv("MYSQL_DB", "agent_platform")

    MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
    MCP_PORT = int(os.getenv("MCP_PORT", "9000"))


settings = Settings()
