"""Cold-start structured extraction (§5.8): raw document text -> an array
of fkb_entry drafts (layer/level/canonical_text/reason), for a human to
review before publish. Uses gen-main (the same tier as U2 draft
generation) — this is a comparably nuanced extraction task, not a cheap
classification.
"""

from string import Template

from prompts import PromptLoader
from pydantic import BaseModel, ConfigDict, Field

from worker.llm.client import GEN_MAIN, LLMClient

TASK_NAME = "fkb_import_extraction"

#: layer/source policy for imported entries: document import only ever
#: proposes facts or standards, never the layers the running system
#: populates itself (§5.8, tech plan §3.2).
_ALLOWED_LAYERS = frozenset({"l1_fact", "l2_standard"})
_ALLOWED_LEVELS = frozenset({"safety_redline", "hard_standard", "preference"})


class FkbEntryDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    layer: str
    level: str
    canonical_text: str
    reason: str


class _ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[FkbEntryDraft] = Field(default_factory=list)


async def extract_entry_drafts(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    document_text: str,
    space_id: str,
) -> list[FkbEntryDraft]:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang="zh", with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(document_text=document_text)
    result = await llm_client.chat(
        model=GEN_MAIN,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    parsed = _ExtractionResult.model_validate_json(result.text)
    return [
        entry
        for entry in parsed.entries
        if entry.layer in _ALLOWED_LAYERS and entry.level in _ALLOWED_LEVELS
    ]
