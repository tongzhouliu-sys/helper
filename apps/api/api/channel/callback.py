"""Draft-confirmation button callback: cancel / modify / send (§5.5 item 1,
§6-F1 step 7, G6 item 1).

Handled entirely inside the webhook request — a button press is a
control-flow action on an already-generated draft, not conversational
content that needs the full U1-U7 pipeline, so it never goes through the
inbox Stream (router.py intercepts it before that enqueue). `deliver()`
(E2-T08) is the only place a ConfirmationToken is ever spent; issuing one
is the one thing only this module is allowed to do (G6 item 1's send
gate).

"Modify" has no free text of its own — WhatsApp button replies carry only
a button id, never user-authored content — so this handler can't merge
"additional_input" it doesn't have yet. It enqueues `regenerate_draft`
and leaves the session in DRAFT_PENDING; the worker-side job function and
the dispatch-side wiring that collects the member's next message as that
input belong to a later task.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from schemas.tokens import ConfirmationToken
from sqlalchemy.ext.asyncio import AsyncEngine

from api.repositories.tables import audit_log
from api.state.drafts import DraftStore
from api.state.session import SessionStateMachine, cancel_draft

logger = logging.getLogger(__name__)

CALLBACK_SEND = "draft_send"
CALLBACK_MODIFY = "draft_modify"
CALLBACK_CANCEL = "draft_cancel"

#: envelope.button_id values this module owns; router.py checks membership
#: here to decide whether a button_reply bypasses the inbox Stream.
DRAFT_CALLBACK_IDS = frozenset({CALLBACK_SEND, CALLBACK_MODIFY, CALLBACK_CANCEL})

#: Deliberately short: deliver() (E2-T08) is expected to run within moments
#: of the confirm press, nowhere near the 72h ceiling (§5.5 item 1).
CONFIRMATION_TOKEN_WINDOW_SECONDS = 5 * 60


class NoActiveDraftError(Exception):
    """Button pressed but this member's session isn't DRAFT_PENDING (e.g.
    the draft already expired past its TTL) — nothing to act on."""


async def _write_audit_log(
    db_engine: AsyncEngine, *, space_id: uuid.UUID, actor: str, action: str, object_ref: str
) -> None:
    async with db_engine.begin() as conn:
        await conn.execute(
            audit_log.insert().values(
                id=uuid.uuid4(),
                space_id=space_id,
                actor=actor,
                action=action,
                object_ref=object_ref,
                ts=datetime.now(UTC),
            )
        )


async def handle_draft_callback(
    *,
    callback_id: str,
    member_id: str,
    space_id: uuid.UUID,
    wa_id: str,
    draft_store: DraftStore,
    session: SessionStateMachine,
    db_engine: AsyncEngine,
    arq_pool: ArqRedis,
    token_secret: str,
) -> dict[str, Any]:
    """Dispatches one of the three draft-confirmation buttons.

    Raises NoActiveDraftError if the member has no DRAFT_PENDING session
    to act on; raises ValueError for any callback_id outside
    DRAFT_CALLBACK_IDS (callers are expected to filter on that set first).
    """
    snapshot = await session.get_state(member_id)
    if snapshot.draft_id is None:
        raise NoActiveDraftError(f"member {member_id} has no active draft")
    draft_id = snapshot.draft_id

    if callback_id == CALLBACK_CANCEL:
        await cancel_draft(draft_store, session, member_id, draft_id)
        logger.info("draft cancelled: member_id=%s draft_id=%s", member_id, draft_id)
        return {"action": "cancelled", "draft_id": draft_id}

    if callback_id == CALLBACK_MODIFY:
        await arq_pool.enqueue_job(
            "regenerate_draft", member_id=member_id, draft_id=draft_id, wa_id=wa_id
        )
        logger.info("draft modify enqueued: member_id=%s draft_id=%s", member_id, draft_id)
        return {"action": "modify_enqueued", "draft_id": draft_id}

    if callback_id == CALLBACK_SEND:
        token = ConfirmationToken(token_secret).issue(
            draft_id, member_id, CONFIRMATION_TOKEN_WINDOW_SECONDS
        )
        await arq_pool.enqueue_job(
            "deliver", draft_id=draft_id, member_id=member_id, confirmation_token=token
        )
        await _write_audit_log(
            db_engine,
            space_id=space_id,
            actor=member_id,
            action="confirmation_token_issued",
            object_ref=draft_id,
        )
        logger.info("draft send enqueued: member_id=%s draft_id=%s", member_id, draft_id)
        return {"action": "send_enqueued", "draft_id": draft_id}

    raise ValueError(f"unknown draft callback id: {callback_id}")
