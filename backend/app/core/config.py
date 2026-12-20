"""Application settings, read only from the environment (CLAUDE.md rule 10)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+psycopg://xoolomarket:xoolomarket@localhost:5432/xoolomarket"
    test_database_url: str | None = None
    db_pool_size: int = 10

    # Auth
    jwt_secret: SecretStr = SecretStr("change-me-in-env")
    jwt_access_ttl_minutes: int = 15
    refresh_ttl_days: int = 30
    cookie_secure: bool = True
    frontend_origin: str = "http://localhost:5173"

    # Rate limiting
    redis_url: str | None = None

    # Storage
    storage_backend: Literal["local", "s3"] = "local"
    media_root: str = "media"
    media_url_prefix: str = "/media"
    s3_endpoint_url: str | None = None
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_public_base_url: str | None = None

    # LLM
    llm_provider: str | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None

    # WhatsApp Cloud API
    whatsapp_access_token: SecretStr | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_graph_version: str | None = None

    # Request limits
    max_json_body_bytes: int = Field(default=1_048_576)
    max_upload_bytes: int = Field(default=8 * 1_048_576)

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
