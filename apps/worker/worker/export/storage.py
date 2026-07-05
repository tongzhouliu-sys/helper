"""Object-storage abstraction for export artifacts (§4.3, §7 "OSS 上传与
export_ref 回写"). One interface so the concrete backend can change
without touching export orchestration — the same posture as
SpeechProvider (§5.6) and the LLM gateway's swappable api_base.

`LocalStorage` is the dev/test backend (writes under a base dir). The
production backend is Aliyun OSS (新加坡, P7); its access position is wired
at deploy time (E6-T06 "OSS 接入位") as another StorageProvider — nothing
in export orchestration changes when it is swapped in, since callers only
depend on this protocol and treat the returned `export_ref` as opaque.
"""

from pathlib import Path
from typing import Protocol


class StorageProvider(Protocol):
    async def upload(self, key: str, data: bytes, *, content_type: str) -> str:
        """Store `data` under `key`; return an opaque export_ref the
        console later resolves to a download."""
        ...


class LocalStorage:
    """Filesystem-backed StorageProvider for dev/test. `export_ref` is the
    written file's path; a production OSS provider returns an object URL
    instead, but callers never inspect the value."""

    def __init__(self, base_dir: Path) -> None:
        self._base_dir = base_dir

    async def upload(self, key: str, data: bytes, *, content_type: str) -> str:
        target = self._base_dir / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return str(target)
