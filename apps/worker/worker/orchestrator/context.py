"""U1 context assembly (§5.1-U1): intent normalization + FKB retrieval +
thread history + language configuration, combined into the space-context
layer (packages/prompts layer ②) that U2 renders alongside its task
template and few-shot examples.
"""

from dataclasses import dataclass
from uuid import UUID

from prompts import PromptLoader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.llm.client import LLMClient
from worker.orchestrator.intent import NormalizedIntent, normalize_intent
from worker.orchestrator.retrieval import RetrievedEntry, retrieve_entries
from worker.tables import communication_event

THREAD_HISTORY_LIMIT = 10


@dataclass(frozen=True)
class ThreadEvent:
    event_type: str
    delivered_at: str


@dataclass(frozen=True)
class AssembledContext:
    normalized_intent: NormalizedIntent
    retrieved_entries: list[RetrievedEntry]
    thread_history: list[ThreadEvent]
    canonical_language: str
    target_language: str


async def fetch_thread_history(
    engine: AsyncEngine,
    space_id: UUID,
    thread_id: UUID,
    *,
    limit: int = THREAD_HISTORY_LIMIT,
) -> list[ThreadEvent]:
    stmt = (
        select(communication_event.c.event_type, communication_event.c.delivered_at)
        .where(
            communication_event.c.space_id == space_id,
            communication_event.c.thread_id == thread_id,
        )
        .order_by(communication_event.c.delivered_at.desc())
        .limit(limit)
    )
    async with engine.connect() as conn:
        rows = (await conn.execute(stmt)).all()
    return [
        ThreadEvent(event_type=row.event_type, delivered_at=row.delivered_at.isoformat())
        for row in rows
    ]


def render_space_context(context: AssembledContext) -> str:
    lines = [
        f"Space canonical language: {context.canonical_language}",
        f"Recipient language: {context.target_language}",
    ]
    if context.retrieved_entries:
        lines.append("Retrieved FKB entries:")
        lines.extend(
            f"- id={entry.entry_id} level={entry.level} text={entry.canonical_text}"
            for entry in context.retrieved_entries
        )
    else:
        lines.append("Retrieved FKB entries: none")

    if context.thread_history:
        lines.append("Recent thread history (most recent first):")
        lines.extend(
            f"- {event.delivered_at} {event.event_type}" for event in context.thread_history
        )

    return "\n".join(lines)


async def assemble_context(
    engine: AsyncEngine,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    space_id: UUID,
    thread_id: UUID,
    speaker_role: str,
    source_lang: str,
    source_text: str,
    canonical_language: str,
    target_language: str,
    query_embedding: list[float] | None = None,
) -> AssembledContext:
    normalized = await normalize_intent(
        llm_client,
        prompt_loader,
        speaker_role=speaker_role,
        source_lang=source_lang,
        source_text=source_text,
        space_id=str(space_id),
    )

    retrieved: list[RetrievedEntry] = []
    if not normalized.is_ambiguous and normalized.canonical_text:
        retrieved = await retrieve_entries(
            engine, space_id, normalized.canonical_text, query_embedding
        )

    history = await fetch_thread_history(engine, space_id, thread_id)

    return AssembledContext(
        normalized_intent=normalized,
        retrieved_entries=retrieved,
        thread_history=history,
        canonical_language=canonical_language,
        target_language=target_language,
    )
