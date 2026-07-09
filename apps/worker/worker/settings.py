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
    #: Draft private domain (P5/G4): the deliver job reads the confirmed
    #: draft from here, and the live conversation handler writes it here.
    redis_draft_url: str = Field(alias="REDIS_DRAFT_URL")

    #: Meta WhatsApp Cloud API credentials (optional). When absent, the worker
    #: skips WhatsApp client init and only routes messages over Web (SSE/Push).
    #: Outbound jobs check wa_client is not None before sending.
    meta_access_token: str | None = Field(default=None, alias="META_ACCESS_TOKEN")
    meta_phone_number_id: str | None = Field(default=None, alias="META_PHONE_NUMBER_ID")

    #: Send gate (§5.5 item 1, G6): deliver() verifies the confirmation_token
    #: the api signed with the same secret.
    confirmation_token_secret: str = Field(alias="CONFIRMATION_TOKEN_SECRET")

    #: ASR (Whisper) for voice input (§5.6). Optional: when unset the live
    #: conversation handler asks the sender to type instead of transcribing,
    #: so a text-only pilot runs without it.
    asr_api_base: str | None = Field(default=None, alias="ASR_API_BASE")
    asr_api_key: str | None = Field(default=None, alias="ASR_API_KEY")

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
