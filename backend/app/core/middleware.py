"""Request tracing, security headers, rate limiting and tenant context."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings
from app.core.security import TokenError, decode_token


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request.state.request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.started_at = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - request.state.started_at) * 1000:.1f}"
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Decode the bearer token once and expose a lightweight principal.

    Authorisation decisions still re-load the user from the database in the
    dependency layer; this middleware only primes the RLS context so that a
    single connection cannot be reused across tenants.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request.state.principal = None
        header = request.headers.get("authorization", "")
        if header.lower().startswith("bearer "):
            token = header[7:].strip()
            try:
                payload = decode_token(token, expected_type="access")
                request.state.principal = {
                    "user_id": payload.get("sub"),
                    "school_id": payload.get("sid"),
                    "role": payload.get("role"),
                    "jti": payload.get("jti"),
                }
            except TokenError:
                request.state.principal = None
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window in-process limiter.

    Deliberately simple: a single-process limiter is honest about its scope.
    For multi-replica deployments the same interface is backed by Redis
    (``app.core.ratelimit``) and enabled when ``REDIS_URL`` is reachable.
    """

    def __init__(
        self,
        app,
        limit: int | None = None,
        window: int | None = None,
        backend=None,
    ) -> None:
        super().__init__(app)
        self.limit = limit or settings.rate_limit_requests
        self.window = window or settings.rate_limit_window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)
        self.backend = backend  # set by the app lifespan when Redis is reachable

    def _client_key(self, request: Request) -> str:
        principal = getattr(request.state, "principal", None)
        if principal:
            return f"u:{principal['user_id']}"
        return f"ip:{request.client.host if request.client else 'unknown'}"

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path.endswith(("/health", "/healthz", "/ready")):
            return await call_next(request)

        key = self._client_key(request)
        if self.backend is not None:
            allowed, retry_after = self.backend.hit(key, self.limit, self.window)
        else:
            now = time.time()
            bucket = self.hits[key]
            while bucket and bucket[0] <= now - self.window:
                bucket.popleft()
            if len(bucket) >= self.limit:
                retry_after = int(self.window - (now - bucket[0])) + 1
                allowed = False
            else:
                bucket.append(now)
                allowed = True
                retry_after = 0

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests. Please slow down.",
                    }
                },
                headers={"Retry-After": str(retry_after)},
            )
        response = await call_next(request)
        return response
