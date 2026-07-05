"""Back-translation for safety-redline content (§5.7 row 4, product U3
rule): the already-delivered target-language text is translated back
into the sender's own language and shown to the sender, so they can spot
a mistranslation of a safety-critical message. Reuses translate_instant()
with source/target swapped — this is a verification aid, not a delivery
path, so it never touches frozen assets or reused_frozen.
"""

from prompts import PromptLoader

from worker.llm.client import LLMClient
from worker.translate.instant import translate_instant


async def generate_back_translation(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    translated_text: str,
    source_lang: str,
    target_lang: str,
    space_id: str,
) -> str:
    result = await translate_instant(
        llm_client,
        prompt_loader,
        source_lang=target_lang,
        target_lang=source_lang,
        source_text=translated_text,
        space_id=space_id,
    )
    return result.text
