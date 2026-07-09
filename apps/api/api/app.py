import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import sentry_sdk
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import create_async_engine

from api.channel.router import router as whatsapp_router
from api.logging import configure_logging
from api.middleware import TraceIdMiddleware
from api.realtime.router import router as realtime_router
from api.routers.audit import router as audit_router
from api.routers.google_auth import router as google_auth_router
from api.routers.wa_binding import router as wa_binding_router
from api.routers.auth import router as auth_router
from api.routers.comm.drafts import router as comm_drafts_router
from api.routers.comm.me import router as comm_me_router
from api.routers.comm.media import router as comm_media_router
from api.routers.comm.push import router as comm_push_router
from api.routers.comm.threads import router as comm_threads_router
from api.routers.episodes import router as episodes_router
from api.routers.exports import router as exports_router
from api.routers.fkb import router as fkb_router
from api.routers.fkb_import import router as fkb_import_router
from api.routers.members import router as members_router
from api.routers.onboarding import router as onboarding_router
from api.routers.shares import router as shares_router
from api.routers.space import router as space_router
from api.routers.summaries import router as summaries_router
from api.settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _make_lifespan(
    settings: Settings,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.db_engine = create_async_engine(settings.database_url)
        app.state.redis_main = Redis.from_url(settings.redis_main_url)
        app.state.redis_draft = Redis.from_url(settings.redis_draft_url)
        # Client-side arq pool: enqueues jobs (e.g. deliver, regenerate_draft)
        # for apps/worker to run — api never executes them itself.
        app.state.arq_pool = await create_pool(RedisSettings.from_dsn(settings.redis_main_url))
        logger.info("infrastructure clients initialized")

        try:
            yield
        finally:
            await app.state.db_engine.dispose()
            await app.state.redis_main.aclose()
            await app.state.redis_draft.aclose()
            await app.state.arq_pool.aclose()
            logger.info("infrastructure clients disposed")

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Settings construction happens before anything
    else so a missing/invalid environment fails fast with a clear error
    (§ acceptance criterion: "配置缺失时启动报错明确").
    """
    settings = settings or get_settings()
    configure_logging()

    if settings.sentry_dsn:
        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment)

    app = FastAPI(title="household-api", lifespan=_make_lifespan(settings))
    app.state.settings = settings
    app.add_middleware(TraceIdMiddleware)

    # CORS: needed for the Google OAuth redirect and the frontend-to-API calls.
    # APP_ORIGIN is the console base URL; allow it explicitly and keep the list
    # tight — no wildcard in production.
    allowed_origins = (
        [settings.app_origin]
        if settings.app_origin
        else ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(whatsapp_router)
    app.include_router(google_auth_router)
    app.include_router(wa_binding_router)
    app.include_router(auth_router)
    app.include_router(space_router)
    app.include_router(members_router)
    app.include_router(episodes_router)
    app.include_router(onboarding_router)
    app.include_router(fkb_router)
    app.include_router(fkb_import_router)
    app.include_router(shares_router)
    app.include_router(exports_router)
    app.include_router(summaries_router)
    app.include_router(audit_router)
    app.include_router(realtime_router)
    app.include_router(comm_media_router)
    app.include_router(comm_drafts_router)
    app.include_router(comm_threads_router)
    app.include_router(comm_me_router)
    app.include_router(comm_push_router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
