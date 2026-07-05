"""Translation-asset lookup (§5.7 row 1): exact/regularized matches only
— never a similarity guess — against fkb_translation (entry-scoped,
frozen only) and phrase_asset (space-wide recurring phrases). A hit
means the existing translation is reused verbatim; nothing here ever
asks an LLM to reword an asset it already found.
"""

import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from worker.tables import fkb_translation, phrase_asset

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    """The "规整" in "精确/规整匹配": collapse whitespace differences that
    would otherwise hide an identical phrase — never a fuzzy/similarity
    match, just formatting noise removed before an exact comparison."""
    return _WHITESPACE_RE.sub(" ", text).strip()


async def find_frozen_translation(conn: AsyncConnection, entry_id: UUID, lang: str) -> str | None:
    row = (
        await conn.execute(
            select(fkb_translation.c.text).where(
                fkb_translation.c.entry_id == entry_id,
                fkb_translation.c.lang == lang,
                fkb_translation.c.state == "frozen",
            )
        )
    ).first()
    return row.text if row is not None else None


async def find_phrase_asset_translation(
    conn: AsyncConnection, space_id: UUID, source_text: str, lang: str
) -> str | None:
    normalized = normalize_text(source_text)
    row = (
        await conn.execute(
            select(phrase_asset.c.translations).where(
                phrase_asset.c.space_id == space_id,
                phrase_asset.c.canonical_text == normalized,
            )
        )
    ).first()
    if row is None:
        return None
    translation = row.translations.get(lang)
    return translation if isinstance(translation, str) else None
