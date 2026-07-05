"""Minimal direct send for the unknown-number guidance reply only.

This is *not* the outbound channel for confirmed content — that's the
single deliver()-gated path built in E1-T08/E2-T08 (G6 item 1). A "you're
not registered" bounce carries no user-authored content, references no
draft, and needs no confirmation_token: it is a same-turn reactive reply
(the sender just messaged us, so we're inside the 24h customer-service
window), not one of the T0-T4 proactive template types, so it doesn't
belong behind that gate or in the template registry either.
"""

import logging

import httpx

logger = logging.getLogger(__name__)

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


async def send_text_message(
    *, access_token: str, phone_number_id: str, to_wa_id: str, body: str
) -> None:
    url = f"{GRAPH_API_BASE}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "text",
        "text": {"body": body},
    }
    headers = {"Authorization": f"Bearer {access_token}"}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
    except httpx.HTTPError:
        logger.exception("failed to send guidance reply to %s", to_wa_id)
