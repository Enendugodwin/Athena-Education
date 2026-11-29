"""ATHENA API application factory."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import (
    accessibility,
    ai,
    assessment,
    attendance,
    auth,
    chat,
    education,
    learning,
    lessons,
    org,
    platform_admin,
    resources,
)
from app.core.config import settings
from app.core.db import healthcheck
from app.core.errors import (
    AppError,
    app_error_handler,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.middleware import (
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
    TenantContextMiddleware,
)

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)

DESCRIPTION = """
ATHENA - a universal, AI-powered inclusive education platform.

* One canonical lesson, many languages and many accessibility variants.
* Deny-by-default tenant isolation enforced by PostgreSQL Row Level Security.
* Every AI operation is recorded as a job with provider, prompt version and cost.
* When no model credential is configured the deterministic offline engine is used
  and the response is labelled `degraded` / `provider=offline-demo`.
"""


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """Attach distributed rate limiting when Redis is available.

        Tests run with the in-process limiter so their outcome never depends on a
        broker, and a single-process demo behaves correctly without Redis.
        """
        if settings.environment != "test":
            from app.core.ratelimit import build_limiter

            limiter = build_limiter()
            if limiter is not None:
                attached = False
                for middleware in app.user_middleware:
                    if getattr(middleware, "cls", None) is RateLimitMiddleware:
                        middleware.kwargs["backend"] = limiter
                        attached = True
                if attached:
                    app.middleware_stack = app.build_middleware_stack()
        yield

    app = FastAPI(
        title="ATHENA API",
        version="0.1.0",
        description=DESCRIPTION,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    # Middleware is added innermost-last: Starlette runs the most recently added
    # middleware first. CORS must be outermost, and the rate limiter must run
    # *after* the tenant middleware so it can key on the authenticated user.
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(TenantContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
        expose_headers=["X-Request-ID", "X-Response-Time-ms"],
    )

    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    prefix = settings.api_prefix
    for module in (
        auth,
        org,
        lessons,
        assessment,
        attendance,
        chat,
        education,
        accessibility,
        resources,
        ai,
        learning,
        platform_admin,
    ):
        app.include_router(module.router, prefix=prefix)
    app.include_router(ai.platform_router, prefix=prefix)
    app.include_router(learning.asset_router, prefix=prefix)

    @app.get("/health", tags=["system"])
    def health() -> dict:
        db_ok = healthcheck()
        return {
            "status": "ok" if db_ok else "degraded",
            "database": db_ok,
            "environment": settings.environment,
            "ai_mode": settings.ai_mode,
            "version": app.version,
        }

    @app.get(f"{prefix}/meta", tags=["system"])
    def meta() -> dict:
        from app.ai.orchestrator import provider_inventory

        return {
            "app": settings.app_name,
            "version": app.version,
            "environment": settings.environment,
            "providers": provider_inventory(),
            "ai_mode": settings.ai_mode,
            "features": {
                "offline_bundles": True,
                "aac": True,
                "translations": True,
                "resource_redistribution": True,
                "pgvector": settings.pgvector_enabled,
            },
            "privacy": {
                "student_identifiers_sent_to_ai": False,
                "ai_job_logs_redact_identifiers": True,
            },
            "timestamp": time.time(),
        }

    @app.middleware("http")
    async def _no_cache_api(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(prefix):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    return app


app = create_app()


