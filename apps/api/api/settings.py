"""Environment-injected configuration (§8: secrets never live in code or DB).

Required fields have no default: constructing Settings() with any of them
missing raises pydantic's ValidationError immediately, so a misconfigured
process fails at boot with a clear message rather than at first request.

WhatsApp (META_*) and Google OAuth fields are optional: omitting them disables
the respective channel/login method instead of preventing the process from
booting. This lets a web-only deployment skip WhatsApp credentials entirely.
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
    phone_encryption_key_id: str | None = Field(default=None, alias="PHONE_ENCRYPTION_KEY_ID")

    #: Meta WhatsApp Cloud API (§4.1). All four are optional: omitting them
    #: disables WhatsApp channel entirely (web-only mode). When set, the
    #: webhook verifies signatures and the gateway can send outbound messages.
    meta_verify_token: str | None = Field(default=None, alias="META_VERIFY_TOKEN")
    meta_app_secret: str | None = Field(default=None, alias="META_APP_SECRET")
    meta_access_token: str | None = Field(default=None, alias="META_ACCESS_TOKEN")
    meta_phone_number_id: str | None = Field(default=None, alias="META_PHONE_NUMBER_ID")

    #: Signs ConfirmationToken (§5.5 item 1, G6): the send gate that
    #: deliver() (E2-T08) requires and that only the confirm-button
    #: callback (this task) is allowed to issue.
    confirmation_token_secret: str = Field(alias="CONFIRMATION_TOKEN_SECRET")

    #: HMAC key for media upload references (V1.1 §4, E7-T07). Kept separate
    #: from CONFIRMATION_TOKEN_SECRET (bug.md BUG-2) so a defect in one signing
    #: domain can't reach the G6 send gate.
    media_hmac_secret: str = Field(alias="MEDIA_HMAC_SECRET")

    #: Google OAuth 2.0 (optional). Omitting these disables Google login.
    #: GOOGLE_REDIRECT_URI must match the URI registered in Google Cloud Console.
    #: APP_ORIGIN is the frontend base URL used to redirect the user after login.
    #: GOOGLE_STATE_SECRET signs the OAuth state token (CSRF); separate from
    #: the G6 send gate (bug.md BUG-2).
    google_client_id: str | None = Field(default=None, alias="GOOGLE_CLIENT_ID")
    google_client_secret: str | None = Field(default=None, alias="GOOGLE_CLIENT_SECRET")
    google_redirect_uri: str | None = Field(default=None, alias="GOOGLE_REDIRECT_URI")
    google_state_secret: str | None = Field(default=None, alias="GOOGLE_STATE_SECRET")
    app_origin: str | None = Field(default=None, alias="APP_ORIGIN")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment
