"""arq worker entrypoint: runs job functions (ASR/generate/translate/... in
later tasks) alongside the always-on inbox Stream dispatcher (§2.1, §2.3).
"""

import asyncio
import contextlib
import logging
from typing import Any

from pywa_async import WhatsApp
from schemas.drafts import InboundMessageType, WebhookEnvelope
from sqlalchemy.ext.asyncio import create_async_engine

from worker.outbound import OutboundClient
from worker.settings import get_settings
from worker.stream_consumer import run_dispatcher

logger = logging.getLogger(__name__)


async def echo_handler(fields: dict[bytes, bytes]) -> None:
    """Smoke-test only (M0 acceptance: "测试号发文本收到echo"). Doesn't touch
    communication_event/message_delivery — there's no real event behind a
    smoke-test round trip, so recording a delivery row would be
    meaningless bookkeeping; record_delivery() is exercised directly by
    its own tests instead.
    """
    envelope = WebhookEnvelope.model_validate_json(fields[b"envelope"])
    if envelope.message_type is not InboundMessageType.TEXT or not envelope.text:
        logger.info("skipping echo for non-text message_id=%s", envelope.message_id)
        return

    settings = get_settings()
    client = WhatsApp(phone_id=settings.meta_phone_number_id, token=settings.meta_access_token)
    outbound = OutboundClient(client)
    result = await outbound.send_text(envelope.wa_id, envelope.text)
    logger.info("echo to %s: %s", envelope.wa_id, result.outcome)


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    ctx["db_engine"] = create_async_engine(settings.database_url)
    ctx["dispatcher_task"] = asyncio.create_task(run_dispatcher(ctx["redis"], echo_handler))
    logger.info("worker started: arq job loop + inbox dispatcher running")


async def shutdown(ctx: dict[str, Any]) -> None:
    task = ctx.get("dispatcher_task")
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    engine = ctx.get("db_engine")
    if engine is not None:
        await engine.dispose()
    logger.info("worker shut down")
