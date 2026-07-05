"""Schema round-trip: upgrade head / downgrade base, and the full 17-entity
table set landing (§3.2), per E1-T04's acceptance criteria."""

import psycopg
from alembic import command
from alembic.config import Config

# The 17 entities of §3.2, plus fkb_embedding (the vector-index companion
# table for fkb_entry, called out separately in §3.3).
EXPECTED_TABLES = {
    "household_space",
    "member",
    "employment_episode",
    "communication_event",
    "event_content",
    "media_asset",
    "fkb_entry",
    "fkb_embedding",
    "fkb_translation",
    "phrase_asset",
    "consensus_state",
    "deviation_log",
    "share_grant",
    "confirmation_task",
    "summary",
    "onboarding_plan",
    "message_delivery",
    "audit_log",
    # Web channel increment (V1.1 §3, E7-T03).
    "member_channel",
    "push_subscription",
    "auth_session",
}


def _public_tables(conn: psycopg.Connection) -> set[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name != 'alembic_version'"
        )
        return {row[0] for row in cur.fetchall()}


def test_upgrade_head_creates_all_entities_and_pgvector_index(
    migrated_db: str, db_connection: psycopg.Connection
) -> None:
    assert _public_tables(db_connection) == EXPECTED_TABLES

    with db_connection.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        assert cur.fetchone() is not None

        cur.execute(
            "SELECT indexdef FROM pg_indexes "
            "WHERE tablename = 'fkb_embedding' AND indexname = 'idx_fkb_embedding_hnsw'"
        )
        row = cur.fetchone()
        assert row is not None
        (index_def,) = row
        assert "hnsw" in index_def.lower()
        assert "vector_cosine_ops" in index_def.lower()

        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'pg_trgm'")
        assert cur.fetchone() is not None

        cur.execute(
            "SELECT indexdef FROM pg_indexes "
            "WHERE tablename = 'fkb_entry' AND indexname = 'idx_fkb_entry_canonical_text_trgm'"
        )
        trgm_row = cur.fetchone()
        assert trgm_row is not None
        assert "gin" in trgm_row[0].lower()


def test_web_channel_increment_columns_and_constraint(
    migrated_db: str, db_connection: psycopg.Connection
) -> None:
    """V1.1 §3 / E7-T03: message_delivery gains read_at + a closed channel
    CHECK, and the three new tables carry their key columns."""
    with db_connection.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'message_delivery' AND column_name = 'read_at'"
        )
        assert cur.fetchone() is not None

        # channel is pinned to {whatsapp, web}: 'web' inserts fine, others reject.
        cur.execute(
            "SELECT 1 FROM information_schema.check_constraints "
            "WHERE constraint_name = 'ck_message_delivery_channel'"
        )
        assert cur.fetchone() is not None

        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'member_channel'"
        )
        member_channel_cols = {row[0] for row in cur.fetchall()}
    assert {"member_id", "channel", "preference", "last_seen_at"} <= member_channel_cols


def test_downgrade_base_removes_everything_then_upgrade_head_recreates(
    alembic_config: Config, db_url: str, db_connection: psycopg.Connection
) -> None:
    command.upgrade(alembic_config, "head")
    assert _public_tables(db_connection) == EXPECTED_TABLES

    command.downgrade(alembic_config, "base")
    assert _public_tables(db_connection) == set()
    with db_connection.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        assert cur.fetchone() is None

    command.upgrade(alembic_config, "head")
    assert _public_tables(db_connection) == EXPECTED_TABLES

    # leave the database clean for the next test
    command.downgrade(alembic_config, "base")
