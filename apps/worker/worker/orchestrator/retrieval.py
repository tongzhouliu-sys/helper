"""FKB retrieval (§5.3): pgvector top-8 similarity is the primary path;
pg_trgm keyword/trigram similarity is the fallback used whenever the
vector path comes back empty (no embedding supplied yet, or a genuine
miss). Every query is space_id-scoped — there is no retrieval path in
this module that can cross a tenant boundary.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.tables import fkb_embedding, fkb_entry

TOP_K = 8

#: pg_trgm's word-boundary trigram extraction has no CJK segmentation: a
#: short query that lands mid-string in the target (not at a word/string
#: boundary) can score far below the operator default (0.3) even for a
#: literal substring match. The `%` operator's built-in threshold is tuned
#: for space-delimited scripts, so the fallback path filters on an explicit,
#: deliberately low floor instead — this is a safety net for when the
#: primary pgvector/real-embedding path is unavailable, not the primary
#: quality mechanism, so a looser floor trading precision for recall is
#: the right default here.
TRIGRAM_SIMILARITY_FLOOR = 0.1

_TRIGRAM_SQL = text(
    """
    SELECT id, canonical_text, level, layer, source, sim FROM (
        SELECT id, canonical_text, level, layer, source,
               similarity(canonical_text, :query_text) AS sim
        FROM fkb_entry
        WHERE space_id = :space_id
    ) scored
    WHERE sim > :similarity_floor
    ORDER BY sim DESC
    LIMIT :limit
    """
)


@dataclass(frozen=True)
class RetrievedEntry:
    entry_id: UUID
    canonical_text: str
    level: str
    layer: str
    source: str


async def retrieve_by_vector(
    engine: AsyncEngine,
    space_id: UUID,
    query_embedding: list[float],
    *,
    limit: int = TOP_K,
) -> list[RetrievedEntry]:
    stmt = (
        select(
            fkb_entry.c.id,
            fkb_entry.c.canonical_text,
            fkb_entry.c.level,
            fkb_entry.c.layer,
            fkb_entry.c.source,
        )
        .select_from(fkb_embedding.join(fkb_entry, fkb_embedding.c.entry_id == fkb_entry.c.id))
        .where(fkb_embedding.c.space_id == space_id)
        .order_by(fkb_embedding.c.embedding.cosine_distance(query_embedding))
        .limit(limit)
    )
    async with engine.connect() as conn:
        rows = (await conn.execute(stmt)).all()
    return [
        RetrievedEntry(
            entry_id=row.id,
            canonical_text=row.canonical_text,
            level=row.level,
            layer=row.layer,
            source=row.source,
        )
        for row in rows
    ]


async def retrieve_by_trigram(
    engine: AsyncEngine,
    space_id: UUID,
    query_text: str,
    *,
    limit: int = TOP_K,
    similarity_floor: float = TRIGRAM_SIMILARITY_FLOOR,
) -> list[RetrievedEntry]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                _TRIGRAM_SQL,
                {
                    "space_id": space_id,
                    "query_text": query_text,
                    "limit": limit,
                    "similarity_floor": similarity_floor,
                },
            )
        ).all()
    return [
        RetrievedEntry(
            entry_id=row.id,
            canonical_text=row.canonical_text,
            level=row.level,
            layer=row.layer,
            source=row.source,
        )
        for row in rows
    ]


async def retrieve_entries(
    engine: AsyncEngine,
    space_id: UUID,
    query_text: str,
    query_embedding: list[float] | None = None,
    *,
    limit: int = TOP_K,
) -> list[RetrievedEntry]:
    if query_embedding is not None:
        vector_results = await retrieve_by_vector(engine, space_id, query_embedding, limit=limit)
        if vector_results:
            return vector_results
    return await retrieve_by_trigram(engine, space_id, query_text, limit=limit)
