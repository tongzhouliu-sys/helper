"""SQLAlchemy Core mirror of the tables apps/worker touches directly
(infra/alembic/versions/0001_*).

A local mirror rather than importing apps/api's repositories package: api
and worker are separate deployable processes that share a database, not
each other's Python internals. Duplication is limited to these few stable
tables; infra/alembic/versions/0001_* remains the actual schema source of
truth.
"""

from sqlalchemy import TIMESTAMP, Column, MetaData, Table, Text
from sqlalchemy.dialects.postgresql import UUID

metadata = MetaData()

message_delivery = Table(
    "message_delivery",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), nullable=False),
    Column("event_id", UUID(as_uuid=True), nullable=False),
    Column("channel", Text, nullable=False),
    Column("wa_message_id", Text),
    Column("template_id", Text),
    Column("status", Text, nullable=False),
    Column("ts", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

member = Table(
    "member",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), nullable=False),
    Column("role", Text, nullable=False),
    Column("preferred_language", Text, nullable=False),
    Column("wa_id", Text, nullable=False),
    Column("phone_enc", Text),
    Column("status", Text, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), nullable=False),
)

audit_log = Table(
    "audit_log",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("space_id", UUID(as_uuid=True), nullable=False),
    Column("actor", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("object_ref", Text, nullable=False),
    Column("ts", TIMESTAMP(timezone=True), nullable=False),
)
