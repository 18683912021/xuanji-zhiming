import asyncio
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.accounts.auth import provision_development_admin
from app.accounts.avatars import router as avatar_router
from app.accounts.calendar_events import router as events_router
from app.accounts.favorites import router as favorites_router
from app.accounts.router import private
from app.accounts.router import router as auth_router
from app.accounts.wishes import router as wish_router
from app.accounts.wishes import wall_router
from app.agent.router import router as agent_router
from app.agent.workflow import build_agent, make_client
from app.benefits.router import router as benefits_router
from app.commerce import router as commerce_router
from app.community.matching import router as matching_router
from app.community.router import router as community_router
from app.content_ops import router as content_router
from app.core.config import Settings, get_settings
from app.core.db import DbSession, create_database
from app.core.errors import install_error_handling
from app.payments.router import router as payment_router
from app.payments.service import sync_pending_orders
from app.payments.wechat import WeChatPay
from app.readings.almanac import router as almanac_router
from app.readings.bazi_routes import router as bazi_study_router
from app.readings.reports import router as report_router
from app.readings.router import catalog_router
from app.readings.router import router as reading_router
from app.readings.shares import router as share_router
from app.social.pairing import router as pairing_router
from app.social.router import router as social_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(api: FastAPI):
        engine, sessions = create_database(settings)
        api.state.sessions = sessions
        api.state.ai_slots = asyncio.Semaphore(settings.ai_max_concurrent)
        api.state.ai_workers = {}
        client = make_client(settings)
        api.state.ai_client = client
        api.state.agent = (
            build_agent(client, settings.ai_model, provider_name=settings.ai_provider)
            if client and settings.ai_enabled
            else None
        )
        payment_client = WeChatPay(settings) if settings.wechat_payment_configured else None
        api.state.wechat_pay = payment_client
        payment_worker = (
            asyncio.create_task(sync_pending_orders(sessions, payment_client)) if payment_client else None
        )
        try:
            if settings.development_admin_enabled:
                async with sessions() as db:
                    await provision_development_admin(db, settings)
            yield
        finally:
            workers = list(api.state.ai_workers.values())
            if payment_worker is not None:
                workers.append(payment_worker)
            for worker in workers:
                worker.cancel()
            if workers:
                await asyncio.gather(*workers, return_exceptions=True)
            if client is not None:
                await client.close()
            if payment_client is not None:
                await payment_client.close()
            await engine.dispose()

    api = FastAPI(
        title="命盘说-万象有解 API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    api.state.settings = settings
    install_error_handling(api)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.web_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )

    @api.get("/api/health/live", tags=["运行状态"])
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @api.get("/api/health/ready", tags=["运行状态"])
    async def ready(db: DbSession) -> dict[str, str]:
        await db.execute(text("select 1 from alembic_version"))
        return {"status": "ok", "database": "ready"}

    for router in (
        auth_router,
        avatar_router,
        commerce_router,
        payment_router,
        content_router,
        private,
        favorites_router,
        events_router,
        wish_router,
        wall_router,
        benefits_router,
        social_router,
        community_router,
        matching_router,
        catalog_router,
        almanac_router,
        reading_router,
        bazi_study_router,
        share_router,
        report_router,
        agent_router,
        pairing_router,
    ):
        api.include_router(router, prefix="/api/v1")
    default_art = Path(__file__).resolve().parents[2] / "frontend/assets/tarot"
    tarot_art = Path(os.environ.get("TAROT_ART_DIR", default_art))
    if tarot_art.is_dir():
        mimetypes.add_type("image/webp", ".webp")
        api.mount("/api/tarot-art/v1", StaticFiles(directory=tarot_art), name="tarot-art")
    return api


app = create_app()
