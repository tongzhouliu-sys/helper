"""Import job pipeline (§5.8): text extraction -> structured draft
extraction -> stored for console review.

`run_import_job` is the plain, explicitly-injected core (used directly by
tests). `run_fkb_import_job` is the arq-ctx entrypoint registered in
WorkerSettings.functions under IMPORT_JOB_NAME — the api enqueues it by
that name on upload (E4-T07 wires this end to end; it is the first
api->worker handoff this codebase actually registers).
"""

from typing import Any

from prompts import PromptLoader

from worker.importer.draft_extraction import extract_entry_drafts
from worker.importer.extractors import extract_text
from worker.importer.store import ImportJobStore
from worker.llm.client import LLMClient

IMPORT_JOB_NAME = "run_fkb_import_job"


async def run_import_job(
    job_store: ImportJobStore,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    job_id: str,
    space_id: str,
    filename: str,
    file_bytes: bytes,
) -> None:
    try:
        document_text = extract_text(filename, file_bytes)
        drafts = await extract_entry_drafts(
            llm_client, prompt_loader, document_text=document_text, space_id=space_id
        )
    except Exception as exc:
        await job_store.save(
            job_id,
            {"status": "failed", "filename": filename, "entries": [], "error": str(exc)},
        )
        raise

    await job_store.save(
        job_id,
        {
            "status": "completed",
            "filename": filename,
            "entries": [entry.model_dump() for entry in drafts],
        },
    )


async def run_fkb_import_job(
    ctx: dict[str, Any],
    *,
    job_id: str,
    space_id: str,
    filename: str,
    file_bytes: bytes,
) -> None:
    """arq entrypoint: __name__ matches IMPORT_JOB_NAME so the api's
    enqueue_job(IMPORT_JOB_NAME, ...) reaches it. Dependencies come from
    the worker ctx (populated in worker.tasks.startup)."""
    await run_import_job(
        ImportJobStore(ctx["redis"]),
        ctx["llm_client"],
        ctx["prompt_loader"],
        job_id=job_id,
        space_id=space_id,
        filename=filename,
        file_bytes=file_bytes,
    )
