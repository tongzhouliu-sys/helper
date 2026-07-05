"""ImportJobStore acceptance case (DEVELOPMENT_PLAN.md E4-T04): save/get
round-trip and an unknown job resolving to nothing.
"""

import fakeredis
import pytest
from worker.importer.store import ImportJobStore


@pytest.fixture
def store() -> ImportJobStore:
    return ImportJobStore(fakeredis.FakeAsyncRedis())


async def test_save_then_get_round_trips(store: ImportJobStore) -> None:
    await store.save("job-1", {"status": "completed", "filename": "x.docx", "entries": []})

    data = await store.get("job-1")

    assert data == {"status": "completed", "filename": "x.docx", "entries": []}


async def test_get_returns_none_when_absent(store: ImportJobStore) -> None:
    assert await store.get("unknown-job") is None
