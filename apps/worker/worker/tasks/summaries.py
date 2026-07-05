"""U6 cycle summaries (§5.1-U6, §6-F4, product §3.5): a cron drafts a
weekly (Sunday) or monthly (month-end) summary per active episode from
the period's communication events and FKB consensus changes, in the
locked four-section structure (已改善 → 认可 → 进行中 → 需注意). The draft
persists as summary(status='draft') and is pushed to the owner for HITL
confirmation; confirm flips it to 'confirmed'. When the 认可 (recognition)
section has nothing genuine to say, the owner is asked to supplement it —
never fabricated (product §3.5).

Like every other orchestrator here, this module is a set of explicitly-
injected async functions plus a thin arq entrypoint (run_cycle_summaries);
the console's summary confirm action (E5-T06) and any button callback both
reach confirm_summary.
"""

import calendar
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from string import Template
from typing import Any
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from schemas.enums import OutboundType
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.channel.templates import load_template_registry, send_template_message
from worker.llm.client import GEN_MAIN, LLMClient
from worker.tables import (
    communication_event,
    consensus_state,
    employment_episode,
    member,
    summary,
)

TASK_NAME = "u6_cycle_summary"
CRON_JOB_NAME = "run_cycle_summaries"

_SECTION_KEYS = ("improved", "recognition", "in_progress", "attention")


@dataclass(frozen=True)
class SummarySections:
    improved: str
    recognition: str
    in_progress: str
    attention: str
    recognition_empty: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "improved": self.improved,
            "recognition": self.recognition,
            "in_progress": self.in_progress,
            "attention": self.attention,
            "recognition_empty": self.recognition_empty,
        }


async def draft_summary_sections(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    period_input: str,
    range_start: date,
    range_end: date,
    space_id: str,
) -> SummarySections:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang="zh", with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(
        period_input=period_input,
        range_start=range_start.isoformat(),
        range_end=range_end.isoformat(),
    )
    result = await llm_client.chat(
        model=GEN_MAIN,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    data = json.loads(result.text)
    recognition = str(data.get("recognition") or "").strip()
    # Trust the model's own flag but also treat a blank recognition as empty,
    # so the "supplement, don't fabricate" branch can never be skipped by a
    # model that forgot to set the flag (product §3.5).
    recognition_empty = bool(data.get("recognition_empty")) or not recognition
    return SummarySections(
        improved=str(data.get("improved") or "").strip(),
        recognition=recognition,
        in_progress=str(data.get("in_progress") or "").strip(),
        attention=str(data.get("attention") or "").strip(),
        recognition_empty=recognition_empty,
    )


async def _gather_period_input(
    engine: AsyncEngine,
    *,
    space_id: UUID,
    episode_id: UUID,
    range_start: date,
    range_end: date,
) -> str:
    """A compact digest of the period's communication events + consensus
    changes — trend material for the model, not a verbatim transcript."""
    start_dt = datetime(range_start.year, range_start.month, range_start.day, tzinfo=UTC)
    end_dt = datetime(range_end.year, range_end.month, range_end.day, 23, 59, 59, tzinfo=UTC)

    async with engine.connect() as conn:
        events = (
            (
                await conn.execute(
                    select(communication_event)
                    .where(
                        communication_event.c.space_id == space_id,
                        communication_event.c.episode_id == episode_id,
                        communication_event.c.delivered_at >= start_dt,
                        communication_event.c.delivered_at <= end_dt,
                    )
                    .order_by(communication_event.c.delivered_at)
                )
            )
            .mappings()
            .all()
        )
        consensus = (
            (
                await conn.execute(
                    select(consensus_state).where(
                        consensus_state.c.space_id == space_id,
                        consensus_state.c.episode_id == episode_id,
                        consensus_state.c.updated_at >= start_dt,
                        consensus_state.c.updated_at <= end_dt,
                    )
                )
            )
            .mappings()
            .all()
        )

    lines = ["Communication events:"]
    if events:
        for ev in events:
            lines.append(f"- {ev['event_type']} (state={ev['state']}, level={ev['level'] or '-'})")
    else:
        lines.append("- (none)")
    lines.append("FKB consensus changes:")
    if consensus:
        for cs in consensus:
            lines.append(f"- entry {cs['entry_id']}: {cs['state']}")
    else:
        lines.append("- (none)")
    return "\n".join(lines)


async def _find_owner(conn: Any, space_id: UUID) -> Any:
    return (
        (
            await conn.execute(
                select(member).where(
                    member.c.space_id == space_id,
                    member.c.role == "owner",
                    member.c.status == "active",
                )
            )
        )
        .mappings()
        .first()
    )


async def draft_cycle_summary(
    engine: AsyncEngine,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    space_id: UUID,
    episode_id: UUID,
    period_type: str,
    range_start: date,
    range_end: date,
) -> UUID:
    """Draft + persist a summary(status='draft') and push it to the owner
    for confirmation. Returns the new summary_id."""
    period_input = await _gather_period_input(
        engine,
        space_id=space_id,
        episode_id=episode_id,
        range_start=range_start,
        range_end=range_end,
    )
    sections = await draft_summary_sections(
        llm_client,
        prompt_loader,
        period_input=period_input,
        range_start=range_start,
        range_end=range_end,
        space_id=str(space_id),
    )

    summary_id = uuid.uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            summary.insert().values(
                id=summary_id,
                space_id=space_id,
                episode_id=episode_id,
                period_type=period_type,
                range_start=range_start,
                range_end=range_end,
                sections=sections.as_dict(),
                status="draft",
                export_ref=None,
                created_at=now,
                updated_at=now,
            )
        )
        owner = await _find_owner(conn, space_id)

    if owner is not None:
        period_label = "本周总结" if period_type == "weekly" else "本月总结"
        note = (
            "「认可」栏本期为空，请补充或确认后发送。"
            if sections.recognition_empty
            else "请查看并确认。"
        )
        await send_template_message(
            wa_client,
            registry,
            to_wa_id=owner["wa_id"],
            outbound_type=OutboundType.T3_SUMMARY_NOTICE,
            language=owner["preferred_language"],
            variables=[period_label, note],
        )

    return summary_id


async def confirm_summary(engine: AsyncEngine, *, summary_id: UUID) -> None:
    """Owner HITL confirmation: flip status draft -> confirmed (§6-F4).
    Idempotent; a missing summary raises."""
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        row = (
            (await conn.execute(select(summary).where(summary.c.id == summary_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ValueError(f"no summary {summary_id}")
        await conn.execute(
            summary.update()
            .where(summary.c.id == summary_id)
            .values(status="confirmed", updated_at=now)
        )


def _period_ranges_for(today: date) -> list[tuple[str, date, date]]:
    """Which summaries are due today: weekly on Sunday (the 7 days ending
    today), monthly on the last day of the month (the whole month)."""
    due: list[tuple[str, date, date]] = []
    if today.weekday() == 6:  # Sunday
        due.append(("weekly", date.fromordinal(today.toordinal() - 6), today))
    last_day = calendar.monthrange(today.year, today.month)[1]
    if today.day == last_day:
        due.append(("monthly", date(today.year, today.month, 1), today))
    return due


async def run_cycle_summaries(ctx: dict[str, Any]) -> None:
    """arq cron entrypoint (registered daily in WorkerSettings.cron_jobs):
    for each due period today, draft a summary for every active episode."""
    engine: AsyncEngine = ctx["db_engine"]
    llm_client: LLMClient = ctx["llm_client"]
    prompt_loader: PromptLoader = ctx["prompt_loader"]
    wa_client: WhatsApp = ctx["wa_client"]
    registry: dict[str, Any] = ctx.get("template_registry") or load_template_registry()

    today = datetime.now(UTC).date()
    due = _period_ranges_for(today)
    if not due:
        return

    async with engine.connect() as conn:
        episodes = (
            (
                await conn.execute(
                    select(employment_episode).where(employment_episode.c.status == "active")
                )
            )
            .mappings()
            .all()
        )

    for episode in episodes:
        for period_type, range_start, range_end in due:
            await draft_cycle_summary(
                engine,
                llm_client,
                prompt_loader,
                wa_client,
                registry,
                space_id=episode["space_id"],
                episode_id=episode["id"],
                period_type=period_type,
                range_start=range_start,
                range_end=range_end,
            )
