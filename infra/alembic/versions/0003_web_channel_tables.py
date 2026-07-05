"""web channel tables and message_delivery tweak

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-05 20:20:00.000000

Lands the V1.1 §3 data-model increment for the Web channel (E7-T03):
three new tables (member_channel / push_subscription / auth_session) and a
message_delivery tweak (channel enum gains 'web' via a CHECK constraint,
plus an explicit read_at column for Web read receipts).

Zero-change declaration (V1.1 §3): the L4 asset tables —
communication_event, event_content, fkb_*, consensus_state, summary,
share_grant, deviation_log — are not touched. "Channel is replaceable, the
assets don't move" is exactly what this migration must not violate.

Raw SQL like 0001/0002. `last_seen_at` is a routing online-hint only — it
never becomes a tracked supervision object (G1 §7 boundary); no G1-banned
identifier appears in any new table or column name (the static check in
infra/scripts/check_migrations_g1.py gates this).
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- message_delivery tweak (V1.1 §3): channel enum + read receipt ------
    # channel had no CHECK before; pin it to the closed {whatsapp, web} set
    # now that a second channel exists (schemas.enums.Channel, E7-T02).
    op.execute(
        "ALTER TABLE message_delivery "
        "ADD CONSTRAINT ck_message_delivery_channel "
        "CHECK (channel IN ('whatsapp','web'))"
    )
    # Web delivery has an explicit read receipt (WhatsApp uses status webhooks).
    op.execute("ALTER TABLE message_delivery ADD COLUMN read_at TIMESTAMPTZ")

    # --- member_channel (new): per-member per-channel preference + online hint
    op.execute(
        """
        CREATE TABLE member_channel (
          id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          member_id    UUID NOT NULL REFERENCES member(id),
          channel      TEXT NOT NULL CHECK (channel IN ('whatsapp','web')),
          preference   TEXT NOT NULL CHECK (preference IN ('primary','secondary','off')),
          last_seen_at TIMESTAMPTZ,
          created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
          UNIQUE (member_id, channel)
        )
        """
    )

    # --- push_subscription (new): Web Push (VAPID) subscriptions --------------
    op.execute(
        """
        CREATE TABLE push_subscription (
          id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          member_id  UUID NOT NULL REFERENCES member(id),
          endpoint   TEXT NOT NULL,
          p256dh     TEXT NOT NULL,
          auth       TEXT NOT NULL,
          ua         TEXT,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          revoked_at TIMESTAMPTZ,
          UNIQUE (member_id, endpoint)
        )
        """
    )
    op.execute("CREATE INDEX idx_push_subscription_member ON push_subscription (member_id)")

    # --- auth_session (new): Web refresh sessions (httpOnly cookie companion) -
    op.execute(
        """
        CREATE TABLE auth_session (
          id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          member_id    UUID NOT NULL REFERENCES member(id),
          refresh_hash TEXT NOT NULL,
          device       TEXT,
          created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
          expires_at   TIMESTAMPTZ NOT NULL,
          revoked_at   TIMESTAMPTZ
        )
        """
    )
    op.execute("CREATE INDEX idx_auth_session_member ON auth_session (member_id)")
    op.execute("CREATE INDEX idx_auth_session_refresh ON auth_session (refresh_hash)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS auth_session CASCADE")
    op.execute("DROP TABLE IF EXISTS push_subscription CASCADE")
    op.execute("DROP TABLE IF EXISTS member_channel CASCADE")
    op.execute("ALTER TABLE message_delivery DROP COLUMN IF EXISTS read_at")
    op.execute("ALTER TABLE message_delivery DROP CONSTRAINT IF EXISTS ck_message_delivery_channel")
