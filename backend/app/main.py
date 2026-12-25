"""FactoryPilot AI FastAPI application entrypoint."""

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.health import router as root_health_router
from app.api.router import api_v1_router
from app.core.config import get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(logging.DEBUG if settings.app_debug else logging.INFO)
    settings.ensure_local_dirs()
    logger.info(
        "Starting %s v%s in %s mode (sarvam_configured=%s)",
        settings.app_name,
        __version__,
        settings.app_env,
        settings.sarvam_configured,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "AI-powered industrial operations coordination platform for Indian manufacturing SMEs. "
            "Human-reviewed breakdown reporting and maintenance workflows."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        started = time.perf_counter()
        response: Response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%.2fms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            extra={"request_id": request_id},
        )
        return response

    app.include_router(root_health_router, include_in_schema=False)
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_app()
