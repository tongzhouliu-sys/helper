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
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from worker.channel.push import build_web_push_sender
from worker.channel.templates import load_template_registry
from worker.channel.web import WebPort
from worker.export.storage import LocalStorage
from worker.handlers.conversation import ConversationDeps
from worker.handlers.dispatch import make_dispatch_handler
from worker.llm.client import LLMClient
from worker.observability.cost import CostRecorder
from worker.outbound import OutboundClient
from worker.settings import Settings, get_settings
from worker.speech.provider import SpeechProvider
from worker.speech.transcript_store import PendingTranscriptStore
from worker.speech.whisper import WhisperSpeechProvider
from worker.state.drafts import DraftStore
from worker.state.session import SessionStateMachine
from worker.stream_consumer import run_dispatcher

logger = logging.getLogger(__name__)


def _build_speech_provider(settings: Settings) -> SpeechProvider | None:
    if settings.asr_api_base and settings.asr_api_key:
        return WhisperSpeechProvider(settings.asr_api_base, settings.asr_api_key)
    logger.info("ASR not configured (ASR_API_BASE/ASR_API_KEY); voice input disabled")
    return None


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    client = WhatsApp(phone_id=settings.meta_phone_number_id, token=settings.meta_access_token)
    outbound = OutboundClient(client)
    redis_draft = Redis.from_url(settings.redis_draft_url)

    ctx["db_engine"] = engine
    # Shared by job/cron functions that need generation, template sends, or
    # the WhatsApp client. arq populates ctx["redis"] (redis-main) itself.
    ctx["llm_client"] = LLMClient(
        settings.llm_api_base,
        settings.llm_api_key,
        cost_recorder=CostRecorder(ctx["redis"]),  # §9 per-space cost accounting
    )
    ctx["prompt_loader"] = PromptLoader()
    ctx["wa_client"] = client
    ctx["template_registry"] = load_template_registry()
    ctx["storage"] = LocalStorage(Path(settings.export_dir))

    # Live conversation loop (M5.1): draft domain + session + transcript +
    # outbound + send-gate secret, consumed by the dispatch handler and the
    # deliver / regenerate_draft / confirm_transcript arq entrypoints.
    ctx["redis_draft"] = redis_draft
    ctx["draft_store"] = DraftStore(redis_draft)
    ctx["session"] = SessionStateMachine(ctx["redis"])
    ctx["transcript_store"] = PendingTranscriptStore(ctx["redis"])
    ctx["outbound"] = outbound
    # delivery routing → Web realtime (E7-T06) + offline Web Push (E7-T11).
    ctx["web_port"] = WebPort(ctx["redis"], engine=engine, push_sender=build_web_push_sender())
    ctx["token_secret"] = settings.confirmation_token_secret

    conversation = ConversationDeps(
        engine=engine,
        llm_client=ctx["llm_client"],
        prompt_loader=ctx["prompt_loader"],
        draft_store=ctx["draft_store"],
        session=ctx["session"],
        transcript_store=ctx["transcript_store"],
        outbound=outbound,
        wa_client=client,
        speech_provider=_build_speech_provider(settings),
    )
    handler = make_dispatch_handler(engine, outbound, settings, conversation)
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
    redis_draft = ctx.get("redis_draft")
    if redis_draft is not None:
        await redis_draft.aclose()
    logger.info("worker shut down")
