"""U1 intent normalization (§5.1-U1, P8): non-canonical shorthand becomes a
canonical-language retrieval sentence via the light model, or an explicit
clarifying question when the input is genuinely ambiguous — U1 never
guesses (product doc rule: "歧义时先问发起方，不猜").
"""

from dataclasses import dataclass
from string import Template

from prompts import PromptLoader

from worker.llm.client import GEN_LIGHT, LLMClient

_AMBIGUOUS_MARKER = "AMBIGUOUS:"


@dataclass(frozen=True)
class NormalizedIntent:
    is_ambiguous: bool
    canonical_text: str | None = None
    clarifying_question: str | None = None


async def normalize_intent(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    speaker_role: str,
    source_lang: str,
    source_text: str,
    space_id: str,
) -> NormalizedIntent:
    assembled = prompt_loader.assemble(
        task_name="u1_intent_normalization", lang=source_lang, with_fewshot=False
    )
    task_prompt = Template(assembled.task).safe_substitute(
        speaker_role=speaker_role, source_lang=source_lang, source_text=source_text
    )
    result = await llm_client.chat(
        model=GEN_LIGHT,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    text = result.text.strip()
    if text.startswith(_AMBIGUOUS_MARKER):
        question = text[len(_AMBIGUOUS_MARKER) :].strip()
        return NormalizedIntent(is_ambiguous=True, clarifying_question=question)
    return NormalizedIntent(is_ambiguous=False, canonical_text=text)
