"""Cross-process payload contracts for events, FKB entries, and confirmation
tasks (§3.2 rows 4/7/13). These are transport DTOs, not ORM rows: identity,
timestamps, and audit columns belong to the persisted tables built in
E1-T04 (infra/alembic).
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from schemas.enums import (
    ConfirmStrength,
    EventType,
    FkbEntrySource,
    FkbEntryStatus,
    FkbLayer,
    Level,
    Visibility,
)


class EventPayload(BaseModel):
    """Confirmed-content contract handed to deliver() (§5.5) once a draft is sent."""

    model_config = ConfigDict(extra="forbid")

    space_id: str
    episode_id: str
    thread_id: str
    event_type: EventType
    initiator_id: str
    visibility: Visibility = Visibility.BOTH
    level: Level | None = None
    related_entries: list[str] = Field(default_factory=list)


class FkbEntryPayload(BaseModel):
    """FKB entry draft/proposal contract (import pipeline §5.8, U5 sediment proposal)."""

    model_config = ConfigDict(extra="forbid")

    space_id: str
    layer: FkbLayer
    level: Level
    canonical_text: str
    reason: str
    source: FkbEntrySource
    status: FkbEntryStatus = FkbEntryStatus.PROPOSED
    parent_id: str | None = None


class ConfirmationTaskPayload(BaseModel):
    """Understanding-confirmation task contract (U4, strength ladder §3.3)."""

    model_config = ConfigDict(extra="forbid")

    member_id: str
    strength: ConfirmStrength
    payload: dict[str, Any]
    related_entry_id: str | None = None
    related_event_id: str | None = None
