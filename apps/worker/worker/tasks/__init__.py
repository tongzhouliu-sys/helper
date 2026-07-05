"""arq worker entrypoint: runs job functions (ASR/generate/translate/... in
later tasks) alongside the always-on inbox Stream dispatcher (§2.1, §2.3).
"""

import asyncio
import contextlib
import logging
from pathlib import Path
from typing import Any

from prompts import PromptLoader
from pywa_async import WhatsApp
from sqlalchemy.ext.asyncio import create_async_engine

from worker.channel.templates import load_template_registry
from worker.export.storage import LocalStorage
from worker.handlers.dispatch import make_dispatch_handler
from worker.llm.client import LLMClient
from worker.observability.cost import CostRecorder
from worker.outbound import OutboundClient
from worker.settings import get_settings
from worker.stream_consumer import run_dispatcher

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    client = WhatsApp(phone_id=settings.meta_phone_number_id, token=settings.meta_access_token)
    outbound = OutboundClient(client)

    ctx["db_engine"] = engine
    # Shared by job/cron functions that need generation, template sends, or
    # the WhatsApp client (e.g. the FKB import job E4-T07, U6 summaries
    # E5-T01). arq populates ctx["redis"] itself.
    ctx["llm_client"] = LLMClient(
        settings.llm_api_base,
        settings.llm_api_key,
        cost_recorder=CostRecorder(ctx["redis"]),  # §9 per-space cost accounting
    )
    ctx["prompt_loader"] = PromptLoader()
    ctx["wa_client"] = client
    ctx["template_registry"] = load_template_registry()
    ctx["storage"] = LocalStorage(Path(settings.export_dir))
    handler = make_dispatch_handler(engine, outbound, settings)
    ctx["dispatcher_task"] = asyncio.create_task(run_dispatcher(ctx["redis"], handler))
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
