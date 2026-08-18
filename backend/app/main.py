"""FastAPI application factory and global wiring.

Creates the app, installs CORS, mounts the versioned API router, and registers
exception handlers that render errors in the project's standard envelope.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import __version__
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.core.middleware import ExceptionEnvelopeMiddleware
from app.schemas.common import ErrorResponse

logger = get_logger("ninenine.app")


def create_app() -> FastAPI:
    configure_logging()

    app = FastAPI(
        title="NineNine API",
        version=__version__,
        description="Intelligent cost-aware RAG framework — backend API.",
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    # Middleware ordering note: add_middleware inserts at the top of the stack,
    # so the LAST call is the OUTERMOST layer. We add the exception-envelope
    # middleware first (inner) and CORS last (outer) so that 5xx envelopes still
    # flow back out through CORS and carry the Access-Control-Allow-Origin header
    # — otherwise browsers see a genuine server error as an opaque network/CORS
    # failure. A pure-ASGI middleware is used (not BaseHTTPMiddleware), whose
    # streaming/task model would bypass the CORS send-wrapper on error.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        ExceptionEnvelopeMiddleware, allow_origins=settings.cors_origin_list
    )

    _register_exception_handlers(app)

    app.include_router(api_router, prefix="/api/v1")

    @app.on_event("startup")
    def _on_startup() -> None:
        logger.info(
            "NineNine backend starting (env=%s, version=%s)",
            settings.ninenine_env,
            __version__,
        )

    return app


def _register_exception_handlers(app: FastAPI) -> None:
    """Render all errors through the standard ErrorResponse envelope."""

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        _request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        body = ErrorResponse(
            message=str(exc.detail),
            error="http_error",
            details={"status_code": exc.status_code},
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        body = ErrorResponse(
            message="Request validation failed.",
            error="validation_error",
            details=exc.errors(),
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    # Note: unhandled 500s are caught by the error-envelope HTTP middleware in
    # create_app(), not here, so their responses still pass through CORS.


app = create_app()
