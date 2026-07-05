"""Frozen-glossary assembly (§5.7 row 2: "LLM 翻译注入空间冻结译文对作术语
表"): every frozen fkb_translation in the space, for the language being
translated into, as (canonical_text, frozen_text) pairs — so a fresh
instant translation stays consistent with vocabulary this household has
already locked in, even for entries the current message isn't about.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from worker.tables import fkb_entry, fkb_translation


async def build_frozen_glossary(
    conn: AsyncConnection, space_id: UUID, lang: str
) -> list[tuple[str, str]]:
    rows = await conn.execute(
        select(fkb_entry.c.canonical_text, fkb_translation.c.text)
        .select_from(fkb_translation.join(fkb_entry, fkb_translation.c.entry_id == fkb_entry.c.id))
        .where(
            fkb_translation.c.space_id == space_id,
            fkb_translation.c.lang == lang,
            fkb_translation.c.state == "frozen",
        )
    )
    return [(row.canonical_text, row.text) for row in rows]
