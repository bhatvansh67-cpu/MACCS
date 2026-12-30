"""Security headers, JSON body-size cap, and per-client write rate limiting."""

import hashlib
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from app.core.config import get_settings

_EXEMPT_PREFIXES = ("/api/v1/webhooks", "/mcp")  # webhooks are HMAC-verified + size-capped already
_WRITE = {"POST", "PUT", "PATCH", "DELETE"}


def install_security(app: FastAPI) -> None:
    settings = get_settings()
    hits: dict[str, deque[float]] = defaultdict(deque)  # ponytail: per-process; Redis if multi-node

    @app.middleware("http")
    async def security_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        exempt = path.startswith(_EXEMPT_PREFIXES)
        if not exempt and request.method in _WRITE and path.startswith("/api/v1"):
            size = int(request.headers.get("content-length") or 0)
            limit = (
                settings.scip_max_bytes if path.endswith("/scip") else settings.max_json_body_bytes
            )
            if size > limit:
                return JSONResponse(status_code=413, content={"error": {"code": "too_large"}})
            ident = hashlib.sha256(
                (
                    request.headers.get("authorization", "")
                    + request.cookies.get("maccs_session", "")
                ).encode()
            ).hexdigest()[:16]
            key = f"{request.client.host if request.client else '-'}:{ident}"
            now = time.monotonic()
            q = hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= settings.rate_limit_per_minute:
                return JSONResponse(
                    status_code=429,
                    content={"error": {"code": "rate_limited"}},
                    headers={"Retry-After": "60"},
                )
            q.append(now)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if path.startswith("/api/"):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'")
        return response
