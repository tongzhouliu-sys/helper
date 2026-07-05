"""First-contact member binding + consent audit trail (§4.5, §8 PDPA).

A member row created ahead of time (seed script / console) starts as
MemberStatus.INVITED. Their first inbound message flips it to ACTIVE and
writes an audit_log consent record — both in one transaction, so a crash
between the two can never leave "bound but unaudited" or "audited but
still invited". The binding-confirmation reply is sent only after that
transaction commits: consent is established by their message arriving,
independent of whether our reply happens to succeed.
"""

import logging
import uuid
from datetime import UTC, datetime

from schemas.enums import MemberStatus
from sqlalchemy import RowMapping, update
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.handlers.consent import (
    CONSENT_ACTION,
    consent_object_ref,
    disclosure_for,
    load_disclosure,
)
from worker.outbound import OutboundClient
from worker.tables import audit_log, member

logger = logging.getLogger(__name__)


def is_first_contact(member_row: RowMapping) -> bool:
    return bool(member_row["status"] == MemberStatus.INVITED)


async def bind_member_and_record_consent(
    engine: AsyncEngine,
    outbound: OutboundClient,
    member_row: RowMapping,
    consent_text: str,
) -> None:
    """First inbound flips INVITED→ACTIVE and records structured consent
    (§8): the member's language + the disclosure version they were shown.
    The PDPA disclosure is sent in the member's own language; `consent_text`
    is a fallback only if the disclosure config lacks it."""
    now = datetime.now(UTC)
    language = member_row["preferred_language"]
    version = str(load_disclosure().get("version", "1.0.0"))
    disclosure_text = disclosure_for(language) or consent_text

    async with engine.begin() as conn:
        await conn.execute(
            update(member)
            .where(member.c.id == member_row["id"])
            .values(status=MemberStatus.ACTIVE.value, updated_at=now)
        )
        await conn.execute(
            audit_log.insert().values(
                id=uuid.uuid4(),
                space_id=member_row["space_id"],
                actor=str(member_row["id"]),
                action=CONSENT_ACTION,
                object_ref=consent_object_ref(member_row["id"], language, version),
                ts=now,
            )
        )

    result = await outbound.send_text(member_row["wa_id"], disclosure_text)
    logger.info(
        "bound member %s (wa_id=%s); confirmation send result=%s",
        member_row["id"],
        member_row["wa_id"],
        result.outcome,
    )
