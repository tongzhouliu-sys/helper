"""Instant translation (§5.7 row 2, U3): the LLM-backed path used whenever
delivery doesn't hit a frozen-translation-asset exact/regularized match.

Frozen-asset reuse (§5.7 row 1: prefer an exact/regularized match against
`fkb_translation`/`phrase_asset`, verbatim, `reused_frozen=true`) lives
in worker.translate.reuse (E3-T06), which calls this module only on a
miss, passing this space's full frozen-glossary as term constraints —
this module never looks either asset table up itself.
"""

from dataclasses import dataclass
from string import Template

from prompts import PromptLoader

from worker.llm.client import GEN_LIGHT, LLMClient

TASK_NAME = "u3_translation"


@dataclass(frozen=True)
class TranslationResult:
    text: str
    #: Always False here — this path is only ever reached on an asset
    #: miss (worker.translate.reuse). Kept on this dataclass so callers
    #: have one result shape regardless of which path produced it.
    reused_frozen: bool = False


def _render_glossary(glossary: list[tuple[str, str]] | None) -> str:
    if not glossary:
        return "(none)"
    return "\n".join(f"- {source_term} = {target_term}" for source_term, target_term in glossary)


async def translate_instant(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    source_lang: str,
    target_lang: str,
    source_text: str,
    space_id: str,
    glossary: list[tuple[str, str]] | None = None,
) -> TranslationResult:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang=target_lang, with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(
        source_lang=source_lang,
        target_lang=target_lang,
        source_text=source_text,
        glossary=_render_glossary(glossary),
    )
    result = await llm_client.chat(
        model=GEN_LIGHT,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    return TranslationResult(text=result.text.strip())
