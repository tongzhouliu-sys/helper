"""Add Google OAuth support and make wa_id optional

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-09 18:16:00.000000

Adds Google OAuth sign-in capability:
1. Adds `google_sub` column to member (TEXT, UNIQUE partial index on non-NULL,
   nullable) — stores the Google-issued subject identifier.
2. Makes `member.wa_id` nullable (removes NOT NULL constraint) so users can
   register via Google without a WhatsApp number.
3. Replaces the unconditional UNIQUE constraint on wa_id with a partial unique
   index (WHERE wa_id IS NOT NULL) so NULL values don't collide.

Zero-change declaration: no G1-banned identifiers. The wa_id routing key (P4)
continues to work — routing code must check `wa_id IS NOT NULL` before sending.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- 1. Drop the old unconditional UNIQUE constraint on member.wa_id -----
    # The constraint name is based on Postgres naming convention for UNIQUE.
    # In migration 0001 we used raw SQL CREATE TABLE with `wa_id TEXT NOT NULL UNIQUE`,
    # so Postgres named the constraint `member_wa_id_key`.
    op.execute("ALTER TABLE member DROP CONSTRAINT IF EXISTS member_wa_id_key")

    # --- 2. Make wa_id nullable -----------------------------------------------
    op.execute("ALTER TABLE member ALTER COLUMN wa_id DROP NOT NULL")

    # --- 3. Add partial unique index (only for non-NULL wa_ids) ---------------
    op.execute(
        "CREATE UNIQUE INDEX idx_member_wa_id_unique ON member (wa_id) WHERE wa_id IS NOT NULL"
    )

    # --- 4. Add google_sub column ---------------------------------------------
    op.execute("ALTER TABLE member ADD COLUMN google_sub TEXT")
    op.execute(
        "CREATE UNIQUE INDEX idx_member_google_sub_unique ON member (google_sub) "
        "WHERE google_sub IS NOT NULL"
    )


def downgrade() -> None:
    # Reverse: restore NOT NULL + unconditional UNIQUE on wa_id, drop google_sub.
    # Note: downgrade will fail if any row has wa_id IS NULL.
    op.execute("DROP INDEX IF EXISTS idx_member_google_sub_unique")
    op.execute("ALTER TABLE member DROP COLUMN IF EXISTS google_sub")
    op.execute("DROP INDEX IF EXISTS idx_member_wa_id_unique")
    op.execute("ALTER TABLE member ALTER COLUMN wa_id SET NOT NULL")
    op.execute("ALTER TABLE member ADD CONSTRAINT member_wa_id_key UNIQUE (wa_id)")
