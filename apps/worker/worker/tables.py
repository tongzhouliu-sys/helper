"""SQLAlchemy Core mirror of message_delivery (infra/alembic/versions/0001_*).

A local, single-table mirror rather than importing apps/api's repositories
package: api and worker are separate deployable processes that share a
database, not each other's Python internals. Duplication is limited to
this one stable table; infra/alembic/versions/0001_* remains the actual
schema source of truth.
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
