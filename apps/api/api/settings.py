"""Environment-injected configuration (§8: secrets never live in code or DB).

Required fields have no default: constructing Settings() with any of them
missing raises pydantic's ValidationError immediately, so a misconfigured
process fails at boot with a clear message rather than at first request.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"

    database_url: str = Field(alias="DATABASE_URL")
    redis_main_url: str = Field(alias="REDIS_MAIN_URL")
    redis_draft_url: str = Field(alias="REDIS_DRAFT_URL")

    #: Sentry hook (§9); unset means no error reporting, not a boot failure.
    sentry_dsn: str | None = Field(default=None, alias="SENTRY_DSN")

    #: Read-slot for the KMS-managed key that encrypts member.phone_enc (§8).
    #: Resolving this into actual key material is out of scope here; whichever
    #: task first writes phone_enc wires the KMS SDK call behind this id.
    phone_encryption_key_id: str | None = Field(default=None, alias="PHONE_ENCRYPTION_KEY_ID")

    #: Meta WhatsApp Cloud API (§4.1). All four required: the webhook can't
    #: verify signatures or do the GET handshake without them, and the
    #: unknown-number guidance reply can't be sent without an access token.
    meta_verify_token: str = Field(alias="META_VERIFY_TOKEN")
    meta_app_secret: str = Field(alias="META_APP_SECRET")
    meta_access_token: str = Field(alias="META_ACCESS_TOKEN")
    meta_phone_number_id: str = Field(alias="META_PHONE_NUMBER_ID")

    #: Signs ConfirmationToken (§5.5 item 1, G6): the send gate that
    #: deliver() (E2-T08) requires and that only the confirm-button
    #: callback (this task) is allowed to issue.
    confirmation_token_secret: str = Field(alias="CONFIRMATION_TOKEN_SECRET")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
