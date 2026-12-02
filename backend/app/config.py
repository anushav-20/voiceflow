"""Central, validated configuration. Everything comes from environment variables."""
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = "sqlite+aiosqlite:///./voiceflow.db"
    redis_url: str = "memory://"  # "memory://" = in-process fallback (dev/tests)

    jwt_secret: str = "dev-secret-change-me-dev-secret-change-me"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    # Fernet key used to encrypt provider API keys at rest (urlsafe base64, 32 bytes)
    encryption_key: str = ""

    # Providers. Empty key -> deterministic mock provider (no network, great for demos/tests)
    elevenlabs_api_key: str = ""
    elevenlabs_base_url: str = "https://api.elevenlabs.io"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com"
    openai_model: str = "gpt-4o-mini"

    # Stripe
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = "whsec_dev"
    stripe_price_pro: str = "price_pro_dev"
    stripe_price_scale: str = "price_scale_dev"
    app_url: str = "http://localhost:3000"

    # Storage (S3). Empty bucket -> local ./data directory
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    local_storage_dir: str = "./data"

    # Concurrency & resilience
    max_concurrent_conversations: int = 200  # per API instance
    provider_timeout_seconds: float = 20.0
    provider_max_retries: int = 3
    breaker_failure_threshold: int = 5
    breaker_reset_seconds: float = 30.0

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    metrics_token: str = ""
    celery_eager: bool = False
    # True: create tables on startup (dev/tests). In production run `python -m app.migrate` once as a Job instead.
    auto_create_tables: bool = True

    @model_validator(mode="after")
    def _production_guards(self) -> "Settings":
        if self.env == "production":
            if self.jwt_secret.startswith("dev-secret") or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a strong random value in production")
            if not self.encryption_key:
                raise ValueError("ENCRYPTION_KEY is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
