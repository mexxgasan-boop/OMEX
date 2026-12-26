"""Сборка приложения FastAPI."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from mexedit import __version__
from mexedit.api.errors import CrashGuardMiddleware, install_error_handlers
from mexedit.api.models import ErrorResponse
from mexedit.api.routes import dashboard, events, jobs, projects, settings, system
from mexedit.api.security import LocalOnlyMiddleware
from mexedit.core.context import AppContext


def create_api() -> FastAPI:
    """Маршруты без контекста и защиты: этого достаточно, чтобы получить описание OpenAPI."""
    api = FastAPI(
        title="MEXEDIT",
        version=__version__,
        lifespan=_lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        responses={"4XX": {"model": ErrorResponse}, "5XX": {"model": ErrorResponse}},
    )
    for module in (system, settings, dashboard, projects, jobs, events):
        api.include_router(module.router)
    install_error_handlers(api)
    return api


def create_app(context: AppContext, port: int) -> FastAPI:
    app = create_api()
    app.state.context = context
    origins = context.config.allowed_origins
    # Добавленный последним middleware выполняется первым: чужой запрос не доходит даже до CORS.
    app.add_middleware(CrashGuardMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(origins),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(
        LocalOnlyMiddleware,
        token=context.config.token.get_secret_value(),
        hosts=[f"127.0.0.1:{port}"],
        origins=origins,
    )
    return app


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    context: AppContext = app.state.context
    context.events.bind(asyncio.get_running_loop())
    metrics = asyncio.create_task(events.publish_metrics(context))
    await asyncio.to_thread(context.jobs.start)
    try:
        yield
    finally:
        await asyncio.to_thread(context.jobs.stop)
        context.events.bind(None)
        metrics.cancel()
        with suppress(asyncio.CancelledError):
            await metrics
