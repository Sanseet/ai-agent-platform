import os


class Settings:
    AGENT_SERVICE_URL = os.getenv("AGENT_SERVICE_URL", "http://agent-service:8001")
    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
    API_KEY = os.getenv("GATEWAY_API_KEY", "dev-local-key")

    RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))


settings = Settings()
