"""U3 full version (§5.7): asset-first reuse before any LLM call. An
entry-level frozen fkb_translation wins first, then a space-wide
phrase_asset match; both are exact/regularized matches only, never a
similarity guess, and both return the asset text verbatim with
reused_frozen=true. Only on a miss does translate_instant() run, armed
with this space's full frozen-glossary as term constraints.
"""

from uuid import UUID

from prompts import PromptLoader
from sqlalchemy.ext.asyncio import AsyncConnection

from worker.llm.client import LLMClient
from worker.translate.assets import find_frozen_translation, find_phrase_asset_translation
from worker.translate.glossary import build_frozen_glossary
from worker.translate.instant import TranslationResult, translate_instant


async def translate_with_reuse(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    conn: AsyncConnection,
    *,
    space_id: UUID,
    source_lang: str,
    target_lang: str,
    source_text: str,
    entry_id: UUID | None = None,
) -> TranslationResult:
    if entry_id is not None:
        frozen = await find_frozen_translation(conn, entry_id, target_lang)
        if frozen is not None:
            return TranslationResult(text=frozen, reused_frozen=True)

    phrase_hit = await find_phrase_asset_translation(conn, space_id, source_text, target_lang)
    if phrase_hit is not None:
        return TranslationResult(text=phrase_hit, reused_frozen=True)

    glossary = await build_frozen_glossary(conn, space_id, target_lang)
    return await translate_instant(
        llm_client,
        prompt_loader,
        source_lang=source_lang,
        target_lang=target_lang,
        source_text=source_text,
        space_id=str(space_id),
        glossary=glossary or None,
    )
