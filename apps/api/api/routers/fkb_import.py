"""Cold-start FKB import (§7.2 "POST /fkb/import · GET /fkb/import/{job}",
§5.8): upload a docx/pdf -> a worker job parses and structures it into
draft entries -> the console reviews/edits each one -> approved entries
publish through the same path any other entry does (api.domain.
fkb_lifecycle, E4-T02).

The job record's Redis key format mirrors worker.importer.store.
ImportJobStore exactly (api and worker never import each other's
internals) — this router creates the "processing" record on upload and
reads it back for status; worker.importer.pipeline fills it in.
"""

import json
import uuid
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel

from api.auth.dependencies import get_current_member
from api.auth.session import SessionData
from api.domain.fkb_lifecycle import propose_entry, publish_entry

router = APIRouter(prefix="/fkb/import", tags=["fkb-import"])

_IMPORT_JOB_KEY_PREFIX = "fkb_import_job:"
#: Kept in sync with worker.importer.extractors._EXTRACTORS_BY_SUFFIX. .md
#: was added once the household's real documents turned out to be plain
#: markdown rather than the docx/pdf the tech plan (§5.8) assumed.
_SUPPORTED_SUFFIXES = frozenset({".docx", ".pdf", ".md"})

#: worker.importer.pipeline.IMPORT_JOB_NAME — the job worker.importer's
#: own package registers under (apps/worker isn't this task's directory
#: for the router half of this feature).
IMPORT_JOB_NAME = "run_fkb_import_job"


def _job_key(job_id: str) -> str:
    return f"{_IMPORT_JOB_KEY_PREFIX}{job_id}"


class ImportJobResponse(BaseModel):
    job_id: str
    status: str
    filename: str
    entries: list[dict[str, Any]]
    error: str | None = None


class ReviewedEntry(BaseModel):
    layer: str
    level: str
    canonical_text: str
    reason: str


class ImportReviewRequest(BaseModel):
    approved_entries: list[ReviewedEntry]


class ImportReviewResponse(BaseModel):
    published_entry_ids: list[UUID]


@router.post("", response_model=ImportJobResponse, status_code=202)
async def upload_document(
    file: UploadFile,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> ImportJobResponse:
    filename = file.filename or ""
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in _SUPPORTED_SUFFIXES:
        raise HTTPException(status_code=422, detail=f"unsupported file type: {filename!r}")

    file_bytes = await file.read()
    job_id = str(uuid.uuid4())
    space_id = session["space_id"]

    redis_main = request.app.state.redis_main
    await redis_main.set(
        _job_key(job_id),
        json.dumps({"status": "processing", "filename": filename, "entries": []}),
        ex=24 * 3600,
    )
    await request.app.state.arq_pool.enqueue_job(
        IMPORT_JOB_NAME,
        job_id=job_id,
        space_id=space_id,
        filename=filename,
        file_bytes=file_bytes,
    )

    return ImportJobResponse(job_id=job_id, status="processing", filename=filename, entries=[])


@router.get("/{job_id}", response_model=ImportJobResponse)
async def get_import_job(
    job_id: str, request: Request, session: SessionData = Depends(get_current_member)
) -> ImportJobResponse:
    raw = await request.app.state.redis_main.get(_job_key(job_id))
    if raw is None:
        raise HTTPException(status_code=404, detail="import job not found")
    data = json.loads(raw)
    return ImportJobResponse(job_id=job_id, **data)


@router.post("/{job_id}/review", response_model=ImportReviewResponse)
async def review_import_job(
    job_id: str,
    payload: ImportReviewRequest,
    request: Request,
    session: SessionData = Depends(get_current_member),
) -> ImportReviewResponse:
    """Publishes each reviewer-approved (and possibly hand-edited) entry
    in one batch (§5.8 "批量发布") — entries the reviewer didn't include
    are simply dropped, never auto-published."""
    raw = await request.app.state.redis_main.get(_job_key(job_id))
    if raw is None:
        raise HTTPException(status_code=404, detail="import job not found")

    space_id = UUID(session["space_id"])
    published_ids: list[UUID] = []
    for entry in payload.approved_entries:
        entry_id = await propose_entry(
            request.app.state.db_engine,
            space_id=space_id,
            layer=entry.layer,
            level=entry.level,
            canonical_text=entry.canonical_text,
            reason=entry.reason,
            source="document_import",
        )
        await publish_entry(
            request.app.state.db_engine,
            request.app.state.arq_pool,
            space_id=space_id,
            entry_id=entry_id,
        )
        published_ids.append(entry_id)

    job_data = json.loads(raw)
    job_data["status"] = "reviewed"
    await request.app.state.redis_main.set(_job_key(job_id), json.dumps(job_data), ex=24 * 3600)

    return ImportReviewResponse(published_entry_ids=published_ids)
