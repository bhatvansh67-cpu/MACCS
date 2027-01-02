from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DEV_SECRET = "change-me-to-a-long-random-string-at-least-32-chars"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://maccs:maccs_dev_password@localhost:5432/maccs"

    session_secret: str = _DEFAULT_DEV_SECRET
    session_ttl_seconds: int = 604800  # 7 days
    session_cookie_name: str = "maccs_session"
    cookie_secure: bool = False

    github_client_id: str = ""
    github_client_secret: str = ""
    github_oauth_redirect_uri: str = "http://localhost:8000/api/v1/auth/github/callback"
    github_oauth_base_url: str = "https://github.com"
    github_api_base_url: str = "https://api.github.com"

    github_app_id: str = ""
    github_app_private_key: str = ""
    github_app_private_key_path: str = ""
    github_webhook_secret: str = ""
    github_webhook_max_bytes: int = 5 * 1024 * 1024  # 5 MB

    index_max_archive_bytes: int = 50 * 1024 * 1024  # 50 MB
    index_max_file_bytes: int = 1 * 1024 * 1024  # 1 MB
    index_max_files: int = 5000
    impact_max_depth: int = 3
    worker_poll_interval_seconds: float = 2.0
    max_json_body_bytes: int = 2 * 1024 * 1024
    scip_max_bytes: int = 20 * 1024 * 1024
    rate_limit_per_minute: int = 600

    embedding_provider: Literal["none", "local_hash", "openai_compat"] = "local_hash"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 128
    embedding_api_key: str = ""
    embedding_base_url: str = "https://api.openai.com/v1"

    frontend_url: str = "http://localhost:3000"

    maccs_dev_seed: bool = False

    otel_exporter_otlp_endpoint: str = ""
    otel_service_name: str = "maccs-api"

    @model_validator(mode="after")
    def validate_production_invariants(self) -> "Settings":
        if self.env == "production":
            if self.maccs_dev_seed:
                raise ValueError("MACCS_DEV_SEED=true is forbidden when ENV=production")
            if self.session_secret == _DEFAULT_DEV_SECRET or len(self.session_secret) < 32:
                raise ValueError(
                    "SESSION_SECRET must be set to a random secret of at least 32 chars "
                    "when ENV=production"
                )
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true when ENV=production")
            if self.embedding_provider == "openai_compat" and not self.embedding_api_key:
                raise ValueError(
                    "EMBEDDING_API_KEY is required when ENV=production and "
                    "EMBEDDING_PROVIDER=openai_compat"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
