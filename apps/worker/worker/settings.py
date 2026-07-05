"""Environment-injected configuration for the worker process (mirrors
apps/api/api/settings.py's fail-fast-at-boot pattern)."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"

    database_url: str = Field(alias="DATABASE_URL")
    redis_main_url: str = Field(alias="REDIS_MAIN_URL")

    meta_access_token: str = Field(alias="META_ACCESS_TOKEN")
    meta_phone_number_id: str = Field(alias="META_PHONE_NUMBER_ID")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
