"""F5 onboarding pack (§6-F5, product §3.6): opening a new episode slices
the published FKB by level into an onboarding_plan — safety_redline on
day 0 (D1), hard_standard within week 1 (W1), preferences released
progressively — batch-initializes the new helper's consensus_state to
'uninformed', then pushes entries day by day, dispatching the same
understanding-confirmation task any published entry gets (E3-T04). Each
push advances uninformed → informed; the helper's confirmation advances
informed → understood (E3-T05). Progress is aggregated live from
consensus_state — onboarding_plan stores no fact copy (product §3.6).
The printable pack is the same data rendered through the export PDF path.
"""

import uuid
from datetime import UTC, datetime
from html import escape
from typing import Any
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from schemas.enums import Level
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from worker.export.pdf import FONT_STACK, render_pdf
from worker.llm.client import LLMClient
from worker.orchestrator.confirmation import build_and_dispatch_confirmation_task
from worker.tables import (
    consensus_state,
    employment_episode,
    fkb_entry,
    member,
    onboarding_plan,
)

# Level → day_offset base: red lines on day 1 (offset 0), hard standards
# within the first week, preferences released progressively from day 7.
_DAY_BY_LEVEL = {"safety_redline": 0, "hard_standard": 1, "preference": 7}
_LEVEL_LABEL = {
    "safety_redline": "安全红线（第 1 天）",
    "hard_standard": "硬性标准（第 1 周）",
    "preference": "家庭偏好（渐进）",
}


def _slice_entries(entries: list[Any]) -> list[dict[str, Any]]:
    """Assign each published entry a day_offset by level; preferences are
    spread one per day from day 7 so they release progressively rather
    than all at once (product §3.6 "偏好渐进")."""
    slices: list[dict[str, Any]] = []
    preference_index = 0
    for entry in entries:
        level = entry["level"]
        base = _DAY_BY_LEVEL.get(level, 7)
        if level == "preference":
            day_offset = base + preference_index
            preference_index += 1
        else:
            day_offset = base
        slices.append({"entry_id": str(entry["id"]), "level": level, "day_offset": day_offset})
    return slices


async def create_onboarding_plan(engine: AsyncEngine, *, space_id: UUID, episode_id: UUID) -> UUID:
    """Slice published entries into a plan and batch-init the episode
    helper's consensus_state to 'uninformed'. Idempotent per episode."""
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        episode = (
            (
                await conn.execute(
                    select(employment_episode).where(employment_episode.c.id == episode_id)
                )
            )
            .mappings()
            .one()
        )
        helper_id = episode["helper_member_id"]
        entries = (
            (
                await conn.execute(
                    select(fkb_entry).where(
                        fkb_entry.c.space_id == space_id,
                        fkb_entry.c.status == "published",
                    )
                )
            )
            .mappings()
            .all()
        )

        existing = {
            row["entry_id"]
            for row in (
                await conn.execute(
                    select(consensus_state.c.entry_id).where(
                        consensus_state.c.episode_id == episode_id,
                        consensus_state.c.helper_member_id == helper_id,
                    )
                )
            ).mappings()
        }
        for entry in entries:
            if entry["id"] in existing:
                continue
            await conn.execute(
                consensus_state.insert().values(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    entry_id=entry["id"],
                    helper_member_id=helper_id,
                    episode_id=episode_id,
                    state="uninformed",
                    created_at=now,
                    updated_at=now,
                )
            )

        plan_id = uuid.uuid4()
        await conn.execute(
            onboarding_plan.insert().values(
                id=plan_id,
                space_id=space_id,
                episode_id=episode_id,
                slices=_slice_entries(list(entries)),
                progress={},
                created_at=now,
                updated_at=now,
            )
        )
    return plan_id


async def push_onboarding_day(
    engine: AsyncEngine,
    wa_client: WhatsApp,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    plan_id: UUID,
    day_offset: int,
) -> list[UUID]:
    """Push the entries scheduled for `day_offset`: advance each helper
    consensus row uninformed → informed and dispatch its understanding-
    confirmation task. Returns the entry_ids pushed."""
    now = datetime.now(UTC)
    async with engine.connect() as conn:
        plan = (
            (await conn.execute(select(onboarding_plan).where(onboarding_plan.c.id == plan_id)))
            .mappings()
            .one()
        )
        episode = (
            (
                await conn.execute(
                    select(employment_episode).where(employment_episode.c.id == plan["episode_id"])
                )
            )
            .mappings()
            .one()
        )
        helper = (
            (await conn.execute(select(member).where(member.c.id == episode["helper_member_id"])))
            .mappings()
            .one()
        )

    due_entry_ids = [UUID(s["entry_id"]) for s in plan["slices"] if s["day_offset"] == day_offset]
    pushed: list[UUID] = []
    for entry_id in due_entry_ids:
        async with engine.begin() as conn:
            entry = (
                (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
                .mappings()
                .first()
            )
            if entry is None:
                continue
            await conn.execute(
                consensus_state.update()
                .where(
                    consensus_state.c.episode_id == plan["episode_id"],
                    consensus_state.c.entry_id == entry_id,
                    consensus_state.c.helper_member_id == helper["id"],
                    consensus_state.c.state == "uninformed",
                )
                .values(state="informed", updated_at=now)
            )
            await build_and_dispatch_confirmation_task(
                conn,
                wa_client,
                llm_client,
                prompt_loader,
                space_id=plan["space_id"],
                member_id=helper["id"],
                to_wa_id=helper["wa_id"],
                event_id=None,
                entry_id=entry_id,
                level=Level(entry["level"]),
                canonical_text=entry["canonical_text"],
                reason=entry["reason"],
                language=helper["preferred_language"],
            )
        pushed.append(entry_id)
    return pushed


async def onboarding_progress(conn: AsyncConnection, *, episode_id: UUID) -> dict[str, int]:
    """Live consensus-state histogram for the episode — read from
    consensus_state, never a stored copy (product §3.6)."""
    rows = (
        await conn.execute(
            select(consensus_state.c.state, func.count())
            .where(consensus_state.c.episode_id == episode_id)
            .group_by(consensus_state.c.state)
        )
    ).all()
    return {state: count for state, count in rows}


def build_onboarding_html(
    entries_by_level: dict[str, list[dict[str, str]]], *, helper_language: str
) -> str:
    """Printable onboarding pack: entries grouped by level in the D1/W1/
    progressive teaching order, the material for the employer's in-person
    walkthrough (product §3.6 — prep + record, not a replacement)."""
    blocks = []
    for level in ("safety_redline", "hard_standard", "preference"):
        items = entries_by_level.get(level, [])
        if not items:
            continue
        lis = "\n".join(
            f"<li><strong>{escape(it['canonical_text'])}</strong>"
            f"<br><span class='reason'>{escape(it.get('reason', ''))}</span></li>"
            for it in items
        )
        blocks.append(f"<h2>{escape(_LEVEL_LABEL[level])}</h2><ul>{lis}</ul>")
    body = "\n".join(blocks)
    return f"""<!doctype html>
<html lang="{escape(helper_language)}">
<head><meta charset="utf-8"><style>
  @page {{ size: A4; margin: 2cm; }}
  body {{ font-family: {FONT_STACK}; color: #222; line-height: 1.6; }}
  h1 {{ font-size: 20px; border-bottom: 2px solid #444; padding-bottom: 6px; }}
  h2 {{ font-size: 15px; margin-top: 18px; }}
  li {{ margin-bottom: 8px; }}
  .reason {{ color: #666; font-size: 12px; }}
</style></head>
<body>
  <h1>入职培训包 / Onboarding Pack</h1>
  {body}
</body>
</html>"""


def render_onboarding_pdf(
    entries_by_level: dict[str, list[dict[str, str]]], *, helper_language: str
) -> bytes:
    return render_pdf(build_onboarding_html(entries_by_level, helper_language=helper_language))


CREATE_PLAN_JOB_NAME = "run_create_onboarding_plan"
PUSH_DAY_JOB_NAME = "run_push_onboarding_day"


async def run_create_onboarding_plan(
    ctx: dict[str, Any], *, space_id: str, episode_id: str
) -> None:
    """arq entrypoint (name == CREATE_PLAN_JOB_NAME): the console enqueues
    this on episode onboarding start."""
    await create_onboarding_plan(
        ctx["db_engine"], space_id=UUID(space_id), episode_id=UUID(episode_id)
    )


async def run_push_onboarding_day(ctx: dict[str, Any], *, plan_id: str, day_offset: int) -> None:
    """arq entrypoint (name == PUSH_DAY_JOB_NAME): pushes one day's slice."""
    await push_onboarding_day(
        ctx["db_engine"],
        ctx["wa_client"],
        ctx["llm_client"],
        ctx["prompt_loader"],
        plan_id=UUID(plan_id),
        day_offset=day_offset,
    )
