"""Monthly summary export + delivery (§6-F4): render a confirmed summary
to a bilingual PDF, store it (export_ref written back to summary), and
deliver it to BOTH parties — a T3 notice template plus the PDF as a
document message (§4.3). Weekly summaries stay in-domain and are not
exported (product §3.5); this path is monthly only.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pywa_async import WhatsApp
from schemas.enums import OutboundType
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.channel.document import send_document_message
from worker.channel.templates import send_template_message
from worker.export.pdf import build_summary_html, render_summary_pdf
from worker.export.storage import StorageProvider
from worker.tables import member, summary

_PDF_CONTENT_TYPE = "application/pdf"


async def export_monthly_summary(
    engine: AsyncEngine,
    storage: StorageProvider,
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    summary_id: UUID,
) -> str:
    """Render + store the PDF, write export_ref back, deliver to both
    parties. Returns the export_ref. Raises on a missing summary."""
    async with engine.connect() as conn:
        row = (
            (await conn.execute(select(summary).where(summary.c.id == summary_id)))
            .mappings()
            .first()
        )
        if row is None:
            raise ValueError(f"no summary {summary_id}")
        members = (
            (await conn.execute(select(member).where(member.c.space_id == row["space_id"])))
            .mappings()
            .all()
        )

    # One PDF in the canonical language with bilingual section labels; each
    # recipient gets it labelled toward their own language.
    export_ref: str | None = None
    for who in members:
        if who["status"] != "active":
            continue
        html = build_summary_html(
            row["sections"],
            period_type=row["period_type"],
            range_start=row["range_start"],
            range_end=row["range_end"],
            recipient_lang=who["preferred_language"],
        )
        pdf_bytes = render_summary_pdf(html)
        if export_ref is None:
            # Store once (canonical/owner rendering) and reuse the ref as the
            # summary's export_ref; per-recipient documents are still sent.
            export_ref = await storage.upload(
                f"summaries/{summary_id}.pdf", pdf_bytes, content_type=_PDF_CONTENT_TYPE
            )
        await send_template_message(
            wa_client,
            registry,
            to_wa_id=who["wa_id"],
            outbound_type=OutboundType.T3_SUMMARY_NOTICE,
            language=who["preferred_language"],
            variables=["月度总结", "请查收附件。"],
        )
        await send_document_message(
            wa_client,
            who["wa_id"],
            pdf_bytes,
            filename=f"summary-{row['range_start']}-{row['range_end']}.pdf",
        )

    if export_ref is None:
        # No active members to render toward — still produce and store the PDF
        # so the console has a downloadable artifact.
        html = build_summary_html(
            row["sections"],
            period_type=row["period_type"],
            range_start=row["range_start"],
            range_end=row["range_end"],
            recipient_lang="zh",
        )
        export_ref = await storage.upload(
            f"summaries/{summary_id}.pdf", render_summary_pdf(html), content_type=_PDF_CONTENT_TYPE
        )

    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.execute(
            summary.update()
            .where(summary.c.id == summary_id)
            .values(export_ref=export_ref, updated_at=now)
        )
    return export_ref


MONTHLY_EXPORT_JOB_NAME = "run_export_monthly_summary"


async def run_export_monthly_summary(ctx: dict[str, Any], *, summary_id: str) -> None:
    """arq entrypoint (name == MONTHLY_EXPORT_JOB_NAME): the console enqueues
    this to render + deliver a confirmed monthly summary's PDF."""
    await export_monthly_summary(
        ctx["db_engine"],
        ctx["storage"],
        ctx["wa_client"],
        ctx["template_registry"],
        summary_id=UUID(summary_id),
    )
