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

    #: First-contact binding text (§4.5, §8 PDPA). Configured plain text for
    #: now; the registered T0 consent_onboarding template replaces this call
    #: site in E3-T07 without changing the binding logic around it.
    consent_message_text: str = Field(
        default=(
            "Welcome! This number is now linked to your household space. "
            "Messages here are used to coordinate daily tasks and standards "
            "with your household. Reply anytime to get started."
        ),
        alias="CONSENT_MESSAGE_TEXT",
    )

    #: LiteLLM Proxy gateway (§5.2). api_base is the only thing that changes
    #: to repoint at the RHCloud MaaS gateway (QT2); business code never
    #: sees it, only the logical model names in infra/llm/router.yaml.
    llm_api_base: str = Field(alias="LITELLM_API_BASE")
    llm_api_key: str = Field(alias="LITELLM_MASTER_KEY")

    #: Local export directory for the dev/test StorageProvider (§7 exports).
    #: Production swaps LocalStorage for an OSS-backed provider at deploy
    #: time (E6-T06); this path is only used by the LocalStorage backend.
    export_dir: str = Field(default="/tmp/household-exports", alias="EXPORT_DIR")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
