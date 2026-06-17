"""Global exception handlers for FastAPI."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.api.schemas.common import ErrorResponse
from src.core.exceptions import AgentPlatformError, ErrorCode


def register_exception_handlers(app: FastAPI) -> None:
    """Register platform-wide exception handlers."""

    @app.exception_handler(AgentPlatformError)
    async def handle_platform_error(
        _request: Request,
        exc: AgentPlatformError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                code=exc.code.value,
                message=exc.message,
                details=exc.details,
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=ErrorResponse(
                code=ErrorCode.VALIDATION_ERROR.value,
                message="Request validation failed",
                details={"errors": exc.errors()},
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                code=ErrorCode.INTERNAL_ERROR.value,
                message="An unexpected error occurred",
                details={"type": type(exc).__name__},
            ).model_dump(),
        )
