"""Local Core table for auth_session (V1.1 §3, migration 0003). Defined in
the auth package rather than the shared repository metadata: it's Web
session plumbing consumed only here, member-scoped (no space_id), and sits
outside the tenant-visibility predicate layer by design.
"""

from sqlalchemy import Column, DateTime, MetaData, Table, Text
from sqlalchemy.dialects.postgresql import UUID

metadata = MetaData()

auth_session = Table(
    "auth_session",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("member_id", UUID(as_uuid=True), nullable=False),
    Column("refresh_hash", Text, nullable=False),
    Column("device", Text),
    Column("created_at", DateTime(timezone=True)),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("revoked_at", DateTime(timezone=True)),
)
