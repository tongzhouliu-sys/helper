"""Import pipeline acceptance case (DEVELOPMENT_PLAN.md E4-T04): a
fixture document runs all the way through to a stored draft array with
every required field populated (the "必填字段完整率" acceptance check —
LLM extraction itself is mocked here, same as everywhere else in this
codebase without live model access; re-verify the quality bar for real
once the actual four business documents replace the fixtures).
"""

import json
from pathlib import Path
from unittest.mock import AsyncMock

import fakeredis
import pytest
from prompts import PromptLoader
from worker.importer.pipeline import run_fkb_import_job, run_import_job
from worker.importer.store import ImportJobStore
from worker.llm.client import ChatResult

FIXTURES = Path(__file__).resolve().parents[2] / "worker" / "importer" / "fixtures"

_MOCK_EXTRACTION = {
    "entries": [
        {
            "layer": "l2_standard",
            "level": "safety_redline",
            "canonical_text": "宝宝哭闹时应立即查看，不可拖延",
            "reason": "安全第一",
        },
        {
            "layer": "l2_standard",
            "level": "hard_standard",
            "canonical_text": "厨房台面清洁需使用中性清洁剂，禁止使用钢丝球",
            "reason": "避免刮伤台面镀层",
        },
        {
            "layer": "l1_fact",
            "level": "preference",
            "canonical_text": "家中有成员对香精过敏",
            "reason": "文档明确说明",
        },
    ]
}

_REQUIRED_FIELDS = ("layer", "level", "canonical_text", "reason")


@pytest.fixture
def job_store() -> ImportJobStore:
    return ImportJobStore(fakeredis.FakeAsyncRedis())


@pytest.fixture
def prompt_loader() -> PromptLoader:
    return PromptLoader()


@pytest.fixture
def fake_llm_client() -> AsyncMock:
    client = AsyncMock()
    client.chat.return_value = ChatResult(
        text=json.dumps(_MOCK_EXTRACTION), prompt_tokens=1, completion_tokens=1
    )
    return client


@pytest.mark.parametrize(
    "filename",
    [
        "sample_house_rules.docx",
        "sample_house_rules.pdf",
        "sample_house_rules_emoji_sections.md",
        "sample_house_rules_trilingual.md",
    ],
)
async def test_import_job_completes_with_fully_populated_drafts(
    job_store: ImportJobStore,
    fake_llm_client: AsyncMock,
    prompt_loader: PromptLoader,
    filename: str,
) -> None:
    file_bytes = (FIXTURES / filename).read_bytes()

    await run_import_job(
        job_store,
        fake_llm_client,
        prompt_loader,
        job_id="job-1",
        space_id="space-1",
        filename=filename,
        file_bytes=file_bytes,
    )

    job = await job_store.get("job-1")
    assert job is not None
    assert job["status"] == "completed"
    assert job["filename"] == filename
    assert len(job["entries"]) > 0

    # required-field completeness rate: every returned draft has all
    # four fields populated with non-empty content.
    complete = [
        entry
        for entry in job["entries"]
        if all(str(entry.get(field, "")).strip() for field in _REQUIRED_FIELDS)
    ]
    assert len(complete) == len(job["entries"])
    completeness_rate = len(complete) / len(job["entries"])
    assert completeness_rate >= 0.8


async def test_run_fkb_import_job_arq_entrypoint_uses_ctx(
    fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    # The arq-registered entrypoint pulls redis / llm_client / prompt_loader
    # from ctx (worker.tasks.startup populates them) and drives run_import_job.
    ctx = {
        "redis": fakeredis.FakeAsyncRedis(),
        "llm_client": fake_llm_client,
        "prompt_loader": prompt_loader,
    }
    file_bytes = (FIXTURES / "sample_house_rules_emoji_sections.md").read_bytes()

    await run_fkb_import_job(
        ctx,
        job_id="job-ctx",
        space_id="space-1",
        filename="sample_house_rules_emoji_sections.md",
        file_bytes=file_bytes,
    )

    job = await ImportJobStore(ctx["redis"]).get("job-ctx")
    assert job is not None
    assert job["status"] == "completed"
    assert len(job["entries"]) == len(_MOCK_EXTRACTION["entries"])


async def test_import_job_failure_is_recorded(
    job_store: ImportJobStore, fake_llm_client: AsyncMock, prompt_loader: PromptLoader
) -> None:
    with pytest.raises(Exception):  # noqa: B017, PT011 - extractor's own error, re-raised
        await run_import_job(
            job_store,
            fake_llm_client,
            prompt_loader,
            job_id="job-2",
            space_id="space-1",
            filename="notes.txt",
            file_bytes=b"plain text",
        )

    job = await job_store.get("job-2")
    assert job is not None
    assert job["status"] == "failed"
    assert job["entries"] == []
