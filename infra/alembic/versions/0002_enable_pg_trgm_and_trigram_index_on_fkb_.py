"""enable pg_trgm and trigram index on fkb_entry

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-05 11:43:08.224144

Adds the pg_trgm fallback path named in tech plan §5.3/§E2-T04: pgvector
top-8 similarity search is the primary retrieval path (§3.3's
fkb_embedding/HNSW index, landed in 0001); this migration adds the
keyword/trigram-similarity fallback for when the vector path comes back
empty (e.g. no embedding computed yet, or a cross-language edge case
per P8).
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX idx_fkb_entry_canonical_text_trgm ON fkb_entry "
        "USING gin (canonical_text gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_fkb_entry_canonical_text_trgm")
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
