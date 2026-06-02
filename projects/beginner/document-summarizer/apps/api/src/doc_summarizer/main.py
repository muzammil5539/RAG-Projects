"""FastAPI application entry point."""

from __future__ import annotations

import logging

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from doc_summarizer.config import get_settings
from doc_summarizer.middleware.request_id import RequestIDMiddleware
from doc_summarizer.middleware.security_headers import SecurityHeadersMiddleware
from doc_summarizer.routers import auth as auth_router
from doc_summarizer.routers import documents as documents_router
from doc_summarizer.routers import health as health_router
from doc_summarizer.routers import models as models_router
from doc_summarizer.routers import summaries as summaries_router
from doc_summarizer.routers import usage as usage_router


def _configure_logging(level: str) -> None:
    logging.basicConfig(level=level)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level)),
        cache_logger_on_first_use=True,
    )


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_logging(settings.log_level)

    app = FastAPI(
        title="Document Summarizer API",
        version="0.1.0",
        debug=settings.debug,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    api_v1 = "/api/v1"
    app.include_router(health_router.router)
    app.include_router(auth_router.router, prefix=api_v1)
    app.include_router(models_router.router, prefix=api_v1)
    app.include_router(documents_router.router, prefix=api_v1)
    app.include_router(summaries_router.router, prefix=api_v1)
    app.include_router(usage_router.router, prefix=api_v1)

    return app


app = create_app()
