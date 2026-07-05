"""G2/G4 governance triggers named in §3.3/§3.4 and DEVELOPMENT_PLAN.md's
E1-T04 acceptance criteria: delivered content is immutable, and archived
episodes reject further writes.
"""

import uuid

import psycopg
import pytest
from psycopg.errors import RaiseException


@pytest.fixture
def seeded_event(migrated_db: str, db_connection: psycopg.Connection) -> dict[str, uuid.UUID]:
    """A space/member/episode/event/event_content fixture, all active."""
    space_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    helper_id = uuid.uuid4()
    episode_id = uuid.uuid4()
    event_id = uuid.uuid4()
    content_id = uuid.uuid4()

    with db_connection.cursor() as cur:
        cur.execute(
            "INSERT INTO household_space (id, canonical_language) VALUES (%s, 'zh')",
            (space_id,),
        )
        cur.execute(
            "INSERT INTO member (id, space_id, role, preferred_language, wa_id) VALUES "
            "(%s, %s, 'owner', 'zh', 'wa-owner'), (%s, %s, 'helper', 'id', 'wa-helper')",
            (owner_id, space_id, helper_id, space_id),
        )
        cur.execute(
            "INSERT INTO employment_episode "
            "(id, space_id, helper_member_id, start_date, status) "
            "VALUES (%s, %s, %s, '2026-01-01', 'active')",
            (episode_id, space_id, helper_id),
        )
        cur.execute(
            "INSERT INTO communication_event "
            "(id, space_id, episode_id, thread_id, event_type, initiator_id) "
            "VALUES (%s, %s, %s, gen_random_uuid(), 'issue_request', %s)",
            (event_id, space_id, episode_id, owner_id),
        )
        cur.execute(
            "INSERT INTO event_content (id, event_id, space_id, source_lang, source_text) "
            "VALUES (%s, %s, %s, 'zh', '厨房台面还有油渍')",
            (content_id, event_id, space_id),
        )

    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "episode_id": episode_id,
        "event_id": event_id,
        "content_id": content_id,
    }


def test_delivered_event_content_rejects_update(
    db_connection: psycopg.Connection, seeded_event: dict[str, uuid.UUID]
) -> None:
    with (
        pytest.raises(RaiseException, match="delivered records are immutable"),
        db_connection.cursor() as cur,
    ):
        cur.execute(
            "UPDATE event_content SET source_text = 'tampered' WHERE id = %s",
            (seeded_event["content_id"],),
        )


def test_delivered_event_content_rejects_delete(
    db_connection: psycopg.Connection, seeded_event: dict[str, uuid.UUID]
) -> None:
    with (
        pytest.raises(RaiseException, match="delivered records are immutable"),
        db_connection.cursor() as cur,
    ):
        cur.execute(
            "DELETE FROM event_content WHERE id = %s",
            (seeded_event["content_id"],),
        )


def test_archived_episode_rejects_new_communication_event(
    db_connection: psycopg.Connection, seeded_event: dict[str, uuid.UUID]
) -> None:
    with db_connection.cursor() as cur:
        cur.execute(
            "UPDATE employment_episode SET status = 'archived' WHERE id = %s",
            (seeded_event["episode_id"],),
        )

    with pytest.raises(RaiseException, match="is archived"), db_connection.cursor() as cur:
        cur.execute(
            "INSERT INTO communication_event "
            "(id, space_id, episode_id, thread_id, event_type, initiator_id) "
            "VALUES (gen_random_uuid(), %s, %s, gen_random_uuid(), 'recognition', %s)",
            (seeded_event["space_id"], seeded_event["episode_id"], seeded_event["owner_id"]),
        )


def test_archived_episode_rejects_state_update_on_existing_event(
    db_connection: psycopg.Connection, seeded_event: dict[str, uuid.UUID]
) -> None:
    with db_connection.cursor() as cur:
        cur.execute(
            "UPDATE employment_episode SET status = 'archived' WHERE id = %s",
            (seeded_event["episode_id"],),
        )

    with pytest.raises(RaiseException, match="is archived"), db_connection.cursor() as cur:
        cur.execute(
            "UPDATE communication_event SET state = 'closed' WHERE id = %s",
            (seeded_event["event_id"],),
        )


def test_active_episode_allows_normal_writes(
    db_connection: psycopg.Connection, seeded_event: dict[str, uuid.UUID]
) -> None:
    """Sanity check: the archive guard only fires once actually archived."""
    with db_connection.cursor() as cur:
        cur.execute(
            "UPDATE communication_event SET state = 'responded' WHERE id = %s",
            (seeded_event["event_id"],),
        )
        cur.execute(
            "SELECT state FROM communication_event WHERE id = %s",
            (seeded_event["event_id"],),
        )
        row = cur.fetchone()
    assert row is not None
    (state,) = row
    assert state == "responded"


def test_audit_log_is_append_only(migrated_db: str, db_connection: psycopg.Connection) -> None:
    space_id = uuid.uuid4()
    log_id = uuid.uuid4()
    with db_connection.cursor() as cur:
        cur.execute(
            "INSERT INTO household_space (id, canonical_language) VALUES (%s, 'zh')",
            (space_id,),
        )
        cur.execute(
            "INSERT INTO audit_log (id, space_id, actor, action, object_ref) "
            "VALUES (%s, %s, 'owner-1', 'publish_entry', 'fkb_entry:123')",
            (log_id, space_id),
        )

    with (
        pytest.raises(RaiseException, match="delivered records are immutable"),
        db_connection.cursor() as cur,
    ):
        cur.execute(
            "UPDATE audit_log SET action = 'tampered' WHERE id = %s",
            (log_id,),
        )
