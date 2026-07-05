"""Employee data export (§3.4-G4, §7.2 "POST /export/helper/{member_id}"):
gather everything tied to one helper — their episodes' communication
events, their consensus rows, and the episodes' summaries — into a JSON +
PDF pack stored via the StorageProvider. G4's "employee can obtain their
own related records" leg; archival + write-rejection is the DB trigger's
job (E1-T04), this is the read/export side.
"""

import json
from collections.abc import Sequence
from html import escape
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.export.pdf import FONT_STACK, render_pdf
from worker.export.storage import StorageProvider
from worker.tables import (
    communication_event,
    consensus_state,
    employment_episode,
    summary,
)

_JSON_CONTENT_TYPE = "application/json"
_PDF_CONTENT_TYPE = "application/pdf"


def _jsonable(row: Any) -> dict[str, Any]:
    return {k: (str(v) if v is not None else None) for k, v in dict(row).items()}


async def build_helper_export_data(
    engine: AsyncEngine, *, space_id: UUID, helper_member_id: UUID
) -> dict[str, Any]:
    """The helper's related records: episodes they worked, those episodes'
    communication events + summaries, and the helper's own consensus rows."""
    async with engine.connect() as conn:
        episodes = (
            (
                await conn.execute(
                    select(employment_episode).where(
                        employment_episode.c.space_id == space_id,
                        employment_episode.c.helper_member_id == helper_member_id,
                    )
                )
            )
            .mappings()
            .all()
        )
        episode_ids = [ep["id"] for ep in episodes]

        events: Sequence[Any] = []
        summaries: Sequence[Any] = []
        if episode_ids:
            events = (
                (
                    await conn.execute(
                        select(communication_event).where(
                            communication_event.c.episode_id.in_(episode_ids)
                        )
                    )
                )
                .mappings()
                .all()
            )
            summaries = (
                (await conn.execute(select(summary).where(summary.c.episode_id.in_(episode_ids))))
                .mappings()
                .all()
            )
        consensus = (
            (
                await conn.execute(
                    select(consensus_state).where(
                        consensus_state.c.space_id == space_id,
                        consensus_state.c.helper_member_id == helper_member_id,
                    )
                )
            )
            .mappings()
            .all()
        )

    return {
        "helper_member_id": str(helper_member_id),
        "episodes": [_jsonable(e) for e in episodes],
        "communication_events": [_jsonable(e) for e in events],
        "consensus_state": [_jsonable(c) for c in consensus],
        "summaries": [_jsonable(s) for s in summaries],
    }


def build_helper_export_html(data: dict[str, Any]) -> str:
    counts = {
        "工作周期": len(data["episodes"]),
        "沟通事件": len(data["communication_events"]),
        "共识记录": len(data["consensus_state"]),
        "周期总结": len(data["summaries"]),
    }
    rows = "\n".join(f"<tr><td>{escape(k)}</td><td>{v}</td></tr>" for k, v in counts.items())
    return f"""<!doctype html>
<html lang="zh"><head><meta charset="utf-8"><style>
  @page {{ size: A4; margin: 2cm; }}
  body {{ font-family: {FONT_STACK}; color: #222; line-height: 1.6; }}
  h1 {{ font-size: 20px; }}
  td {{ border: 1px solid #ddd; padding: 6px; }}
</style></head><body>
  <h1>雇员相关记录导出 / Employee Records Export</h1>
  <p>member: {escape(data["helper_member_id"])}</p>
  <table>{rows}</table>
</body></html>"""


async def export_helper_records(
    engine: AsyncEngine,
    storage: StorageProvider,
    *,
    space_id: UUID,
    helper_member_id: UUID,
) -> dict[str, str]:
    """Build the pack, store JSON + PDF, return their refs."""
    data = await build_helper_export_data(
        engine, space_id=space_id, helper_member_id=helper_member_id
    )
    json_ref = await storage.upload(
        f"exports/helper/{helper_member_id}.json",
        json.dumps(data, ensure_ascii=False).encode("utf-8"),
        content_type=_JSON_CONTENT_TYPE,
    )
    pdf_ref = await storage.upload(
        f"exports/helper/{helper_member_id}.pdf",
        render_pdf(build_helper_export_html(data)),
        content_type=_PDF_CONTENT_TYPE,
    )
    return {"json_ref": json_ref, "pdf_ref": pdf_ref}


HELPER_EXPORT_JOB_NAME = "run_helper_export"


async def run_helper_export(ctx: dict[str, Any], *, space_id: str, helper_member_id: str) -> None:
    """arq entrypoint (name == HELPER_EXPORT_JOB_NAME): the console enqueues
    this to produce a helper's export pack."""
    await export_helper_records(
        ctx["db_engine"],
        ctx["storage"],
        space_id=UUID(space_id),
        helper_member_id=UUID(helper_member_id),
    )
