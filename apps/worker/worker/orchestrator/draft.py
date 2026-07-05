"""U2 structured draft generation + Guard (§5.1-U2, §5.4, §3.4-G3).

The 800-char draft-body cap and the closed field set (no score/attitude/
personality fields) are already enforced by DraftOutput's own schema
(packages/schemas, E1-T03) — Pydantic's `extra="forbid"` config rejects
any field the model invents, and `source_text`'s `max_length` rejects an
oversized draft. Both failure modes flow through the same retry-then-
degrade path as a malformed JSON response; this module doesn't
re-implement either check, it just wires generation to that existing
contract and adds the one check the schema can't express on its own:
scanning `tone_flags` values for language that would make a "message
phrasing" hint into a person's character label instead.
"""

import logging
import re
from dataclasses import dataclass
from string import Template

from prompts import PromptLoader
from pydantic import ValidationError
from schemas.drafts import DraftOutput
from schemas.enums import EventType

from worker.llm.client import GEN_MAIN, LLMClient
from worker.orchestrator.context import AssembledContext, render_space_context

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2  # one try + one retry, per "失败重试一次后降级"

MANUAL_PROMPT_FALLBACK_TEXT = "抱歉，AI 暂时无法整理这条内容，请直接输入您想发送给对方的文字。"

#: G3: tone_flags describes *message phrasing risk* to the sender (e.g.
#: "may_sound_accusatory"), never a person's character. A flag matching
#: this pattern would make it a personality label instead — exactly what
#: G3 forbids — so the Guard rejects it and the draft is retried/degraded
#: rather than delivered with the label intact.
TONE_FLAG_BLACKLIST_PATTERN = re.compile(
    r"(lazy|careless|dishonest|rude|stupid|incompetent|untrustworthy|"
    r"disrespectful|懒|粗心|不诚实|无能|不负责任|态度差|人品)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DraftGenerationResult:
    success: bool
    draft: DraftOutput | None = None
    fallback_text: str | None = None


def check_g3_compliance(draft: DraftOutput) -> list[str]:
    """Returns a list of violations; empty means the draft is compliant."""
    return [
        f"tone_flags contains a personality label, not a phrasing hint: {flag!r}"
        for flag in draft.tone_flags
        if TONE_FLAG_BLACKLIST_PATTERN.search(flag)
    ]


def _render_retrieved_entries(context: AssembledContext) -> str:
    if not context.retrieved_entries:
        return "none"
    return "; ".join(
        f"{entry.entry_id} (level={entry.level}): {entry.canonical_text}"
        for entry in context.retrieved_entries
    )


def _build_prompt(
    prompt_loader: PromptLoader,
    context: AssembledContext,
    *,
    event_type: EventType,
    speaker_role: str,
    source_lang: str,
    source_text: str,
    target_lang: str,
) -> str:
    assembled = prompt_loader.assemble(
        task_name=f"u2_{event_type.value}",
        lang=source_lang,
        space_context=render_space_context(context),
    )
    task_prompt = Template(assembled.task).safe_substitute(
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=source_text,
        retrieved_entries=_render_retrieved_entries(context),
        target_lang=target_lang,
    )
    return "\n\n---\n\n".join(
        segment
        for segment in (assembled.system, assembled.space_context, task_prompt, assembled.fewshot)
        if segment
    )


async def generate_draft(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    context: AssembledContext,
    *,
    event_type: EventType,
    speaker_role: str,
    source_lang: str,
    source_text: str,
    target_lang: str,
    space_id: str,
) -> DraftGenerationResult:
    prompt = _build_prompt(
        prompt_loader,
        context,
        event_type=event_type,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=source_text,
        target_lang=target_lang,
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        result = await llm_client.chat(
            model=GEN_MAIN,
            messages=[{"role": "user", "content": prompt}],
            space_id=space_id,
        )

        try:
            draft = DraftOutput.model_validate_json(result.text)
        except (ValidationError, ValueError) as exc:
            logger.warning(
                "draft generation attempt %s/%s failed schema validation: %s",
                attempt,
                MAX_ATTEMPTS,
                exc,
            )
            continue

        violations = check_g3_compliance(draft)
        if violations:
            logger.warning(
                "draft generation attempt %s/%s failed G3 guard: %s",
                attempt,
                MAX_ATTEMPTS,
                violations,
            )
            continue

        return DraftGenerationResult(success=True, draft=draft)

    logger.error(
        "draft generation failed after %s attempts; degrading to manual prompt", MAX_ATTEMPTS
    )
    return DraftGenerationResult(success=False, fallback_text=MANUAL_PROMPT_FALLBACK_TEXT)
