"""Import job scratch state (§5.8): one record per uploaded document,
from "processing" through the reviewer's own edits, before batch
publish. Redis-backed (redis-main) rather than a DB table — an import
job isn't one of this schema's 17 entities; once reviewed, approved
entries become real fkb_entry rows via the normal publish path
(api.domain.fkb_lifecycle, E4-T02), and this scratch record can expire.

Mirrors DraftStore's cross-process pattern (apps/api/api/state/drafts.py
/ apps/worker/worker/state/drafts.py): api creates the job record on
upload and reads it back for GET /fkb/import/{job}; worker fills it in
once parsing finishes. Same key format, independently duplicated in each
process rather than imported across the api/worker boundary.
"""

import json
from typing import Any

from redis.asyncio import Redis

IMPORT_JOB_TTL_SECONDS = 24 * 3600
_KEY_PREFIX = "fkb_import_job:"


def import_job_key(job_id: str) -> str:
    return f"{_KEY_PREFIX}{job_id}"


class ImportJobStore:
    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def save(
        self,
        job_id: str,
        data: dict[str, Any],
        *,
        ttl_seconds: int = IMPORT_JOB_TTL_SECONDS,
    ) -> None:
        await self._redis.set(import_job_key(job_id), json.dumps(data), ex=ttl_seconds)

    async def get(self, job_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(import_job_key(job_id))
        return json.loads(raw) if raw is not None else None
