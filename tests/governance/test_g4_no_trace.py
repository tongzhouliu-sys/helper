"""G4 — lifecycle & no-trace (§3.4-G4): a cancelled draft leaves no key in
the draft domain (取消即销毁、不留痕). The draft store lives in Redis with
persistence disabled; here fakeredis stands in for that domain.
"""

import fakeredis
from worker.state.drafts import DraftStore


async def test_cancelled_draft_leaves_no_key() -> None:
    store = DraftStore(fakeredis.FakeAsyncRedis())
    await store.save("owner_1", "draft_1", {"target_text": "..."})
    assert await store.exists("owner_1", "draft_1") is True

    await store.delete("owner_1", "draft_1")  # cancel

    assert await store.exists("owner_1", "draft_1") is False
    assert await store.get("owner_1", "draft_1") is None
