"""LocalStorage round-trip (DEVELOPMENT_PLAN.md E5-T02): the dev/test
StorageProvider writes bytes under a key and returns a resolvable ref.
"""

from pathlib import Path

from worker.export.storage import LocalStorage


async def test_local_storage_upload_writes_and_returns_ref(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    ref = await storage.upload(
        "summaries/abc.pdf", b"%PDF-1.4 data", content_type="application/pdf"
    )
    written = Path(ref)
    assert written.exists()
    assert written.read_bytes() == b"%PDF-1.4 data"
    # Nested key path is created.
    assert written.parent.name == "summaries"
