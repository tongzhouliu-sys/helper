"""Import job pipeline (§5.8): text extraction -> structured draft
extraction -> stored for console review. Plain function with explicit
dependencies rather than an arq ctx-shaped job — registering it under
IMPORT_JOB_NAME in WorkerSettings.functions is later wiring work, same
as every other api->worker handoff in this codebase.
"""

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
