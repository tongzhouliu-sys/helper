"""U3 cultural annotation (§6-F2: "送达雇主时附文化注释（可选）"): an
optional, short note attached only when delivering helper -> owner,
explaining a language/register convention that a literal translation
could obscure — never a judgment of the helper's character or attitude
(G3). F1's instant translation (worker.translate.instant) is unchanged
and never calls this; owner -> helper delivery has no annotation step.
"""

from string import Template

from prompts import PromptLoader

from worker.llm.client import GEN_LIGHT, LLMClient

TASK_NAME = "u3_cultural_annotation"
_NONE_MARKER = "NONE"


async def generate_cultural_annotation(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    source_lang: str,
    target_lang: str,
    source_text: str,
    space_id: str,
) -> str | None:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang=target_lang, with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(
        source_lang=source_lang, target_lang=target_lang, source_text=source_text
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
    if not text or text == _NONE_MARKER:
        return None
    return text
