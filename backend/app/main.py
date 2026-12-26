"""The web application: ``uvicorn app.main:app``."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles

from app.api import chat, documents, providers, queries, system
from app.api.errors import install_error_handlers
from app.core.config import Settings
from app.core.limits import BodyLimit
from app.core.security import SameSiteOnly
from app.services import Models, Services

_FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
# What a form adds around its file
_FORM_OVERHEAD = 64 * 1024


def create_app(settings: Settings | None = None, models: Models | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        services = await run_in_threadpool(
            Services, settings, models or Models.from_settings(settings)
        )
        await run_in_threadpool(services.start)
        app.state.services = services
        yield
        await run_in_threadpool(services.stop)

    app = FastAPI(
        title=settings.api_title,
        version=settings.api_version,
        description="Answers questions about your own documents with a local model",
        lifespan=lifespan,
        # frontend/docs has them, with the exact version of what it loads
        docs_url=None,
        redoc_url=None,
        # Clients may post JSON without a Content-Type header
        strict_content_type=False,
    )
    app.add_middleware(BodyLimit, max_bytes=settings.max_upload_bytes + _FORM_OVERHEAD)
    app.add_middleware(SameSiteOnly, allowed_hosts=settings.allowed_hosts)
    install_error_handlers(app)
    for router in (documents.router, chat.router, queries.router, providers.router, system.router):
        app.include_router(router)
    app.mount("/", StaticFiles(directory=_FRONTEND, html=True), name="frontend")
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
_NOISY = "httpx httpx2 httpcore httpcore2 anthropic primp alembic huggingface_hub"
for noisy in _NOISY.split():
    logging.getLogger(noisy).setLevel(logging.WARNING)

app = create_app()
