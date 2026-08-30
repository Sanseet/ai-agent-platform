import os


class Settings:
    AGENT_SERVICE_URL = os.getenv("AGENT_SERVICE_URL", "http://agent-service:8001")
    REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

    # Deliberately simple: a single shared API key, checked against a
    # request header. Real auth (OAuth2/JWT/per-client keys) is out of
    # scope by design -- the brief for this project explicitly calls out
    # avoiding complex auth for a fresher project. This still demonstrates
    # the *shape* of gateway-level auth: reject before the request reaches
    # any downstream service.
    API_KEY = os.getenv("GATEWAY_API_KEY", "dev-local-key")

    RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))


settings = Settings()
