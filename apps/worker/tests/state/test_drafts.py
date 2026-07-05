from redis.asyncio import Redis
from worker.state.drafts import DRAFT_TTL_SECONDS, DraftStore, draft_key


def test_draft_key_format() -> None:
    assert draft_key("member-1", "draft-1") == "draft:member-1:draft-1"


async def test_save_and_get_round_trip(redis: Redis) -> None:
    store = DraftStore(redis)
    await store.save("member-1", "draft-1", {"raw_inputs": ["厨房"]})

    result = await store.get("member-1", "draft-1")
    assert result == {"raw_inputs": ["厨房"]}


async def test_get_missing_draft_returns_none(redis: Redis) -> None:
    store = DraftStore(redis)
    assert await store.get("member-1", "no-such-draft") is None


async def test_exists(redis: Redis) -> None:
    store = DraftStore(redis)
    assert await store.exists("member-1", "draft-1") is False
    await store.save("member-1", "draft-1", {"raw_inputs": []})
    assert await store.exists("member-1", "draft-1") is True


async def test_delete_removes_the_key_entirely(redis: Redis) -> None:
    """G4 precursor: after cancel, the draft key must not exist at all —
    not a soft-deleted/empty value, the key itself is gone."""
    store = DraftStore(redis)
    await store.save("member-1", "draft-1", {"raw_inputs": ["厨房"]})
    assert await store.exists("member-1", "draft-1") is True

    await store.delete("member-1", "draft-1")

    assert await store.exists("member-1", "draft-1") is False
    assert await store.get("member-1", "draft-1") is None
    assert await redis.exists(draft_key("member-1", "draft-1")) == 0


async def test_delete_of_nonexistent_draft_is_a_no_op(redis: Redis) -> None:
    store = DraftStore(redis)
    await store.delete("member-1", "never-existed")  # should not raise


async def test_save_sets_a_72_hour_ttl_by_default(redis: Redis) -> None:
    store = DraftStore(redis)
    await store.save("member-1", "draft-1", {"raw_inputs": []})

    ttl = await redis.ttl(draft_key("member-1", "draft-1"))
    assert 0 < ttl <= DRAFT_TTL_SECONDS


async def test_save_accepts_a_custom_ttl(redis: Redis) -> None:
    store = DraftStore(redis)
    await store.save("member-1", "draft-1", {"raw_inputs": []}, ttl_seconds=60)

    ttl = await redis.ttl(draft_key("member-1", "draft-1"))
    assert 0 < ttl <= 60


async def test_drafts_are_isolated_per_owner(redis: Redis) -> None:
    """Two different members' drafts never collide, even with the same
    draft_id — one party's draft key is structurally unreachable by
    knowing only the other party's member_id (§5.5 item 4 isolation)."""
    store = DraftStore(redis)
    await store.save("owner-1", "draft-x", {"raw_inputs": ["from owner"]})
    await store.save("helper-1", "draft-x", {"raw_inputs": ["from helper"]})

    assert await store.get("owner-1", "draft-x") == {"raw_inputs": ["from owner"]}
    assert await store.get("helper-1", "draft-x") == {"raw_inputs": ["from helper"]}
