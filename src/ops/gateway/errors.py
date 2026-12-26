from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from ops.providers.base import ProviderError


class OpenAIHTTPError(Exception):
    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        error_type: str = "invalid_request_error",
        code: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.error_type = error_type
        self.code = code
        self.headers = headers or {}


def error_payload(message: str, *, error_type: str, code: str | None = None) -> dict[str, Any]:
    return {
        "error": {
            "message": message.replace("\r", " ").replace("\n", " "),
            "type": error_type,
            "param": None,
            "code": code,
        }
    }


async def openai_http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, OpenAIHTTPError)
    if _is_api_v1(request):
        code = exc.code or "api_error"
        if exc.status_code == 401:
            code = "unauthorized"
        elif exc.status_code == 403:
            code = "forbidden"
        elif exc.status_code == 404:
            code = "not_found"
        return JSONResponse(
            _problem_payload(request, exc.status_code, exc.message, code),
            status_code=exc.status_code,
            headers=exc.headers,
        )
    return JSONResponse(
        error_payload(exc.message, error_type=exc.error_type, code=exc.code),
        status_code=exc.status_code,
        headers=exc.headers,
    )


def _problem_payload(request: Request, status: int, detail: str, code: str) -> dict[str, Any]:
    titles = {
        400: "Bad Request",
        401: "Unauthorized",
        403: "Forbidden",
        404: "Not Found",
        409: "Conflict",
        422: "Unprocessable Entity",
    }
    return {
        "type": f"https://ops.local/problems/{code}",
        "title": titles.get(status, "Error"),
        "status": status,
        "detail": detail.replace("\r", " ").replace("\n", " "),
        "trace_id": request.headers.get("x-request-id"),
    }


def _is_api_v1(request: Request) -> bool:
    return request.url.path.startswith("/api/v1")


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    first = exc.errors()[0] if exc.errors() else {}
    location = ".".join(str(part) for part in first.get("loc", []))
    message = str(first.get("msg", "invalid request"))
    if location:
        message = f"{location}: {message}"
    if _is_api_v1(request):
        return JSONResponse(
            _problem_payload(request, 400, message, "invalid_request"), status_code=400
        )
    return JSONResponse(
        error_payload(message, error_type="invalid_request_error", code="invalid_request"),
        status_code=400,
    )


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    error_type = "invalid_request_error" if exc.status_code < 500 else "server_error"
    if _is_api_v1(request):
        code = {401: "unauthorized", 403: "forbidden", 404: "not_found"}.get(
            exc.status_code, str(exc.status_code)
        )
        return JSONResponse(
            _problem_payload(request, exc.status_code, str(exc.detail), code),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )
    return JSONResponse(
        error_payload(str(exc.detail), error_type=error_type, code=str(exc.status_code)),
        status_code=exc.status_code,
        headers=getattr(exc, "headers", None),
    )


async def provider_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProviderError)
    error_type = {
        "rate_limit": "rate_limit_error",
        "quota_exhausted": "insufficient_quota",
        "auth": "authentication_error",
        "invalid": "invalid_request_error",
        "unsupported_capability": "invalid_request_error",
        "timeout": "timeout_error",
    }.get(exc.kind, "server_error")
    status = exc.status_code if exc.status_code < 600 else 502
    headers = {
        "x-ops-model": exc.model,
        "x-ops-reason": f"{exc.provider}: {exc.kind}",
    }
    return JSONResponse(
        error_payload(exc.public_message(), error_type=error_type, code=exc.kind),
        status_code=status,
        headers=headers,
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if _is_api_v1(request):
        return JSONResponse(
            _problem_payload(request, 500, "internal server error", "internal_error"),
            status_code=500,
        )
    return JSONResponse(
        error_payload("internal server error", error_type="server_error", code="internal_error"),
        status_code=500,
    )
