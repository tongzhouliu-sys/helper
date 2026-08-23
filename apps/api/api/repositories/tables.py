"""SQLAlchemy Core table definitions mirroring infra/alembic/versions/0001_*.

Hand-declared rather than reflected: reflection would need a live DB
connection at import time, which is fragile for a library module. Columns
here match the migration; if the two drift, integration tests against a
real migrated database (apps/api/tests/repositories/) will surface it.
"""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    MetaData,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

metadata = MetaData()

household_space = Table(
    "household_space",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("canonical_language", Text, nullable=False),
    Column("language_set", ARRAY(Text), nullable=False),
    Column("config", JSONB, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

member = Table(
    "member",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("role", Text, nullable=False),
    Column("preferred_language", Text, nullable=False),
    Column("wa_id", Text, nullable=True),  # nullable: Google-only users have no WA number
    Column("google_sub", Text, nullable=True),  # Google OAuth subject identifier
    Column("phone_enc", Text),
    Column("status", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

employment_episode = Table(
    "employment_episode",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("helper_member_id", UUID(as_uuid=True), ForeignKey("member.id"), nullable=False),
    Column("start_date", Date, nullable=False),
    Column("end_date", Date),
    Column("status", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

communication_event = Table(
    "communication_event",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column(
        "episode_id",
        UUID(as_uuid=True),
        ForeignKey("employment_episode.id"),
        nullable=False,
    ),
    Column("thread_id", UUID(as_uuid=True), nullable=False),
    Column("event_type", Text, nullable=False),
    Column("initiator_id", UUID(as_uuid=True), ForeignKey("member.id"), nullable=False),
    Column("visibility", Text, nullable=False),
    Column("level", Text),
    Column("related_entries", ARRAY(UUID(as_uuid=True)), nullable=False),
    Column("state", Text, nullable=False),
    Column("delivered_at", TIMESTAMP(timezone=True), nullable=False),
)

event_content = Table(
    "event_content",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("event_id", UUID(as_uuid=True), nullable=False),
    Column("space_id", UUID(as_uuid=True), nullable=False),
    Column("source_lang", Text, nullable=False),
    Column("source_text", Text, nullable=False),
    Column("translations", JSONB, nullable=False),
    Column("media_refs", ARRAY(UUID(as_uuid=True)), nullable=False),
    Column("reused_frozen", Boolean, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
)

fkb_entry = Table(
    "fkb_entry",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("layer", Text, nullable=False),
    Column("level", Text, nullable=False),
    Column("canonical_text", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("source", Text, nullable=False),
    Column("version", Integer, nullable=False),
    Column("parent_id", UUID(as_uuid=True), ForeignKey("fkb_entry.id")),
    Column("status", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

fkb_embedding = Table(
    "fkb_embedding",
    metadata,
    Column(
        "entry_id",
        UUID(as_uuid=True),
        ForeignKey("fkb_entry.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("embedding", Vector(1024), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

fkb_translation = Table(
    "fkb_translation",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("entry_id", UUID(as_uuid=True), ForeignKey("fkb_entry.id"), nullable=False),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("lang", Text, nullable=False),
    Column("text", Text, nullable=False),
    Column("state", Text, nullable=False),
    Column("frozen_by_event_id", UUID(as_uuid=True), ForeignKey("communication_event.id")),
    Column("version", Integer, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

consensus_state = Table(
    "consensus_state",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("entry_id", UUID(as_uuid=True), ForeignKey("fkb_entry.id"), nullable=False),
    Column("helper_member_id", UUID(as_uuid=True), ForeignKey("member.id"), nullable=False),
    Column(
        "episode_id",
        UUID(as_uuid=True),
        ForeignKey("employment_episode.id"),
        nullable=False,
    ),
    Column("state", Text, nullable=False),
    Column("confirmed_at", TIMESTAMP(timezone=True)),
    Column("method", Text),
    Column("evidence_event_id", UUID(as_uuid=True), ForeignKey("communication_event.id")),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

confirmation_task = Table(
    "confirmation_task",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("member_id", UUID(as_uuid=True), ForeignKey("member.id"), nullable=False),
    Column("event_id", UUID(as_uuid=True), ForeignKey("communication_event.id")),
    Column("entry_id", UUID(as_uuid=True), ForeignKey("fkb_entry.id")),
    Column("strength", Text, nullable=False),
    Column("payload", JSONB, nullable=False),
    Column("response", JSONB),
    Column("state", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

summary = Table(
    "summary",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column(
        "episode_id",
        UUID(as_uuid=True),
        ForeignKey("employment_episode.id"),
        nullable=False,
    ),
    Column("period_type", Text, nullable=False),
    Column("range_start", Date, nullable=False),
    Column("range_end", Date, nullable=False),
    Column("sections", JSONB, nullable=False),
    Column("status", Text, nullable=False),
    Column("export_ref", Text),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

onboarding_plan = Table(
    "onboarding_plan",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column(
        "episode_id",
        UUID(as_uuid=True),
        ForeignKey("employment_episode.id"),
        nullable=False,
    ),
    Column("slices", JSONB, nullable=False),
    Column("progress", JSONB, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

share_grant = Table(
    "share_grant",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("scope", Text, nullable=False),
    Column("target", Text, nullable=False),
    Column("object_id", UUID(as_uuid=True), nullable=False),
    Column("granted_by", UUID(as_uuid=True), ForeignKey("member.id"), nullable=False),
    Column(
        "notice_event_id",
        UUID(as_uuid=True),
        ForeignKey("communication_event.id"),
        nullable=False,
    ),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
)

audit_log = Table(
    "audit_log",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), ForeignKey("household_space.id"), nullable=False),
    Column("actor", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("object_ref", Text, nullable=False),
    Column("ts", TIMESTAMP(timezone=True), nullable=False),
)
