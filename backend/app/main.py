import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.database import check_database, dispose_engine
from app.core.logging import configure_logging, request_id_var
from app.core.permissions import AuthorizationError
from app.core.security_headers import install_security
from app.core.telemetry import configure_telemetry, instrument_fastapi
from app.integrations.mcp.server import build_streamable_http_app
from app.schemas.common import ErrorDetail, ErrorResponse, HealthResponse


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    configure_telemetry(settings.otel_service_name, settings.otel_exporter_otlp_endpoint)
    yield
    await dispose_engine()


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, request_id=request_id_var.get())
    )
    return JSONResponse(status_code=status_code, content=body.model_dump())


def create_app() -> FastAPI:
    app = FastAPI(
        title="MACCS / Shared Context Intelligence API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[get_settings().frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    instrument_fastapi(app)
    install_security(app)

    @app.middleware("http")
    async def request_id_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_var.set(req_id)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response

    @app.exception_handler(AuthorizationError)
    async def authz_error_handler(_request: Request, exc: AuthorizationError) -> JSONResponse:
        return _error_response(status.HTTP_403_FORBIDDEN, "forbidden", str(exc))

    @app.exception_handler(HTTPException)
    async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return _error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, _exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "validation_error",
            "Request validation failed",
        )

    @app.get("/healthz", response_model=HealthResponse, tags=["system"])
    async def healthz() -> HealthResponse:
        return HealthResponse(status="ok")

    @app.get("/readyz", response_model=HealthResponse, tags=["system"])
    async def readyz() -> JSONResponse:
        if await check_database():
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=HealthResponse(status="ready").model_dump(),
            )
        return _error_response(
            status.HTTP_503_SERVICE_UNAVAILABLE, "database_unavailable", "Database is not ready"
        )

    @app.get("/.well-known/oauth-protected-resource", tags=["auth"])
    async def oauth_protected_resource(request: Request) -> dict[str, object]:
        base = str(request.base_url).rstrip("/")
        return {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "bearer_methods_supported": ["header"],
        }

    @app.get("/.well-known/oauth-authorization-server", tags=["auth"])
    async def oauth_authorization_server(request: Request) -> dict[str, object]:
        base = str(request.base_url).rstrip("/")
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/api/v1/auth/github",
            "token_endpoint": f"{base}/api/v1/auth/github/callback",
            "response_types_supported": ["code"],
            "token_endpoint_auth_methods_supported": ["none"],
        }

    app.include_router(api_v1_router)
    app.mount("/mcp", build_streamable_http_app(app))
    return app


app = create_app()
