"""Freeze-on-first-understood (§5.7 row 3 "首确即冻"): the first time a
helper's confirmation for an entry+language reaches understood, that
language's fkb_translation is locked — reused verbatim from then on,
never silently re-generated. A later manual revision of a frozen
translation is a new version, not an edit of the frozen row itself
(that revision flow is a later task's job; this hook only performs the
first freeze).

Lives in apps/worker (not apps/api, where consensus_state actually flips
to understood today, E3-T05) because api and worker are separate
deployable processes that never import each other's internals; wiring
this call into that confirmation-response path is later work.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection

from worker.tables import fkb_translation


async def freeze_translation_if_first_understood(
    conn: AsyncConnection,
    *,
    entry_id: UUID,
    lang: str,
    frozen_by_event_id: UUID,
) -> bool:
    """Returns True if this call performed the freeze (the row was still
    machine_draft), False if it was already frozen — idempotent, so a
    second "understood" for the same entry+lang is a no-op here."""
    result = await conn.execute(
        fkb_translation.update()
        .where(
            fkb_translation.c.entry_id == entry_id,
            fkb_translation.c.lang == lang,
            fkb_translation.c.state == "machine_draft",
        )
        .values(
            state="frozen",
            frozen_by_event_id=frozen_by_event_id,
            updated_at=datetime.now(UTC),
        )
    )
    return bool(result.rowcount)
