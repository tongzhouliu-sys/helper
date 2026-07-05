"""Session state machine acceptance cases (DEVELOPMENT_PLAN.md E2-T03):
full transition coverage, cancel leaves no draft key behind, and a second
draft for the same member is blocked by the conflict rule.
"""

import pytest
from redis.asyncio import Redis
from schemas.enums import SessionState
from worker.state.drafts import DraftStore, draft_key
from worker.state.session import (
    STATE_TTL_SECONDS,
    DraftConflict,
    SessionStateMachine,
    build_draft_conflict_prompt,
    cancel_draft,
    state_key,
)


def test_state_key_format() -> None:
    assert state_key("member-1") == "state:member-1"


async def test_default_state_is_idle_when_no_key_exists(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    snapshot = await machine.get_state("member-1")
    assert snapshot.state is SessionState.IDLE
    assert snapshot.draft_id is None
    assert snapshot.confirm_task_id is None


async def test_begin_draft_transitions_idle_to_draft_pending(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    snapshot = await machine.begin_draft("member-1", "draft-1")

    assert snapshot.state is SessionState.DRAFT_PENDING
    assert snapshot.draft_id == "draft-1"

    persisted = await machine.get_state("member-1")
    assert persisted == snapshot


async def test_begin_confirm_transitions_idle_to_confirm_pending(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    snapshot = await machine.begin_confirm("member-1", "task-1")

    assert snapshot.state is SessionState.CONFIRM_PENDING
    assert snapshot.confirm_task_id == "task-1"


async def test_resolve_to_idle_from_draft_pending(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    await machine.begin_draft("member-1", "draft-1")

    await machine.resolve_to_idle("member-1")

    snapshot = await machine.get_state("member-1")
    assert snapshot.state is SessionState.IDLE
    assert snapshot.draft_id is None


async def test_resolve_to_idle_from_confirm_pending(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    await machine.begin_confirm("member-1", "task-1")

    await machine.resolve_to_idle("member-1")

    snapshot = await machine.get_state("member-1")
    assert snapshot.state is SessionState.IDLE


async def test_begin_draft_while_draft_pending_raises_conflict_without_changing_state(
    redis: Redis,
) -> None:
    machine = SessionStateMachine(redis)
    original = await machine.begin_draft("member-1", "draft-1")

    with pytest.raises(DraftConflict) as exc_info:
        await machine.begin_draft("member-1", "draft-2")

    assert exc_info.value.snapshot.draft_id == "draft-1"

    # the second (conflicting) draft must never have overwritten the first
    unchanged = await machine.get_state("member-1")
    assert unchanged == original
    assert unchanged.draft_id == "draft-1"


async def test_begin_draft_while_confirm_pending_raises_conflict(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    await machine.begin_confirm("member-1", "task-1")

    with pytest.raises(DraftConflict) as exc_info:
        await machine.begin_draft("member-1", "draft-1")

    assert exc_info.value.snapshot.state is SessionState.CONFIRM_PENDING
    assert exc_info.value.snapshot.confirm_task_id == "task-1"


async def test_conflict_prompt_offers_append_or_start_new() -> None:
    prompt = build_draft_conflict_prompt("draft-1")
    assert prompt["existing_draft_id"] == "draft-1"
    button_ids = {button["id"] for button in prompt["buttons"]}
    assert button_ids == {"append_to_draft", "start_new_item"}


async def test_state_key_has_a_72_hour_ttl(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    await machine.begin_draft("member-1", "draft-1")

    ttl = await redis.ttl(state_key("member-1"))
    assert 0 < ttl <= STATE_TTL_SECONDS


async def test_two_members_states_do_not_collide(redis: Redis) -> None:
    machine = SessionStateMachine(redis)
    await machine.begin_draft("owner-1", "draft-a")
    await machine.begin_confirm("helper-1", "task-b")

    owner_state = await machine.get_state("owner-1")
    helper_state = await machine.get_state("helper-1")
    assert owner_state.state is SessionState.DRAFT_PENDING
    assert helper_state.state is SessionState.CONFIRM_PENDING


# --- cancel_draft orchestration (G4 precursor) ------------------------------


async def test_cancel_draft_deletes_the_key_and_resets_to_idle(redis: Redis) -> None:
    draft_store = DraftStore(redis)
    session = SessionStateMachine(redis)

    await draft_store.save("member-1", "draft-1", {"raw_inputs": ["厨房"]})
    await session.begin_draft("member-1", "draft-1")

    await cancel_draft(draft_store, session, "member-1", "draft-1")

    assert await redis.exists(draft_key("member-1", "draft-1")) == 0
    assert await draft_store.get("member-1", "draft-1") is None
    snapshot = await session.get_state("member-1")
    assert snapshot.state is SessionState.IDLE


async def test_after_cancel_a_new_draft_can_begin_without_conflict(redis: Redis) -> None:
    draft_store = DraftStore(redis)
    session = SessionStateMachine(redis)

    await draft_store.save("member-1", "draft-1", {"raw_inputs": ["厨房"]})
    await session.begin_draft("member-1", "draft-1")
    await cancel_draft(draft_store, session, "member-1", "draft-1")

    snapshot = await session.begin_draft("member-1", "draft-2")
    assert snapshot.state is SessionState.DRAFT_PENDING
    assert snapshot.draft_id == "draft-2"
