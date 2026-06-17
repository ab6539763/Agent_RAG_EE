"""Agent Platform FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from src import __version__
from src.api.container import AppContainer, create_app_container
from src.api.exception_handlers import register_exception_handlers
from src.api.routes import agents, health, platform, rag, tools
from src.core.config import Settings, get_settings


def create_app(
    settings: Settings | None = None,
    *,
    container: AppContainer | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        settings: Optional settings override.
        container: Optional pre-wired container (for testing).
    """
    resolved_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if getattr(app.state, "container", None) is None:
            app.state.container = await create_app_container(resolved_settings)
        await app.state.container.startup()
        try:
            yield
        finally:
            await app.state.container.shutdown()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        lifespan=lifespan,
        debug=resolved_settings.debug,
    )

    if container is not None:
        app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    prefix = resolved_settings.api_prefix
    app.include_router(health.router)
    app.include_router(platform.router)
    app.include_router(agents.router, prefix=prefix)
    app.include_router(rag.router, prefix=prefix)
    app.include_router(tools.router, prefix=prefix)

    console_dir = Path(__file__).resolve().parent / "static" / "console"
    if console_dir.exists():
        app.mount("/console", StaticFiles(directory=str(console_dir), html=True), name="console")

    return app


app = create_app()
