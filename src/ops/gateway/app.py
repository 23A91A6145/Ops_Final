from __future__ import annotations

import hmac
import mimetypes
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from ops import __version__
from ops.gateway import errors
from ops.gateway.api_v1 import ApiV1Error, api_v1_error_handler
from ops.gateway.api_v1 import router as api_v1_router
from ops.gateway.errors import OpenAIHTTPError
from ops.gateway.memory_routes import router as memory_router
from ops.gateway.project_routes import router as project_router
from ops.gateway.rate_limit import bucket_for, client_ip
from ops.gateway.routes import router
from ops.gateway.security import is_loopback, parse_basic_password, request_origin_error
from ops.gateway.state import GatewayState, build_state
from ops.gateway.studio import router as studio_router
from ops.gateway.workflow_routes import router as workflow_router
from ops.gateway.workspace_routes import router as workspace_router
from ops.paths import resource_path
from ops.providers.base import ProviderError

MAX_BODY_BYTES = 2 * 1024 * 1024
UPLOAD_PATHS = {"/v1/ops/upload", "/v1/ops/tasks", "/v1/ops/context"}
STUDIO_DIR = resource_path("web", "studio")
NEXT_DIR = resource_path("apps", "web", "dist")
mimetypes.add_type("application/manifest+json", ".webmanifest")


class StudioStaticFiles(StaticFiles):
    """Serve a single-page app and fall back to index.html for client routes."""

    async def get_response(self, path: str, scope: Any) -> Any:
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not path.startswith(("assets/", "favicon")):
                return await super().get_response("index.html", scope)
            raise
        if response.status_code == 404 and not path.startswith(("assets/", "favicon")):
            return await super().get_response("index.html", scope)
        return response


def create_app(
    state: GatewayState | None = None,
    *,
    mock: bool = False,
    config_path: str | None = None,
) -> FastAPI:
    runtime = state or build_state(config_path=config_path, mock=mock)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        runtime.logger.info("gateway_started", providers=runtime.registry.enabled())
        try:
            yield
        finally:
            await runtime.registry.aclose()
            close_rl = getattr(runtime.rate_limiter, "aclose", None)
            if close_rl is not None:
                await close_rl()
            runtime.close()
            runtime.logger.info("gateway_stopped")

    app = FastAPI(
        title="Ops Adaptive Model Optimizer",
        version=__version__,
        description="Local OpenAI-compatible gateway for coding agents",
        lifespan=lifespan,
    )
    app.state.gateway = runtime
    app.include_router(memory_router)
    app.include_router(workflow_router)
    app.include_router(project_router)
    app.include_router(router)
    app.include_router(api_v1_router)
    app.include_router(studio_router)
    app.include_router(workspace_router)
    if runtime.config.studio.enabled and (STUDIO_DIR / "index.html").exists():
        app.mount("/app", StudioStaticFiles(directory=STUDIO_DIR, html=True), name="studio")

        @app.get("/", include_in_schema=False)
        async def root() -> RedirectResponse:
            return RedirectResponse("/app/", status_code=307)

    if runtime.config.studio.enabled and (NEXT_DIR / "index.html").exists():
        app.mount("/next", StudioStaticFiles(directory=NEXT_DIR, html=True), name="next")

    app.add_exception_handler(ApiV1Error, api_v1_error_handler)
    app.add_exception_handler(OpenAIHTTPError, errors.openai_http_error_handler)
    app.add_exception_handler(RequestValidationError, errors.validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, errors.http_exception_handler)
    app.add_exception_handler(ProviderError, errors.provider_error_handler)
    app.add_exception_handler(Exception, errors.unhandled_error_handler)

    @app.middleware("http")
    async def limit_body(request: Request, call_next: Any) -> Any:
        limit = MAX_BODY_BYTES
        if request.url.path in UPLOAD_PATHS:
            limit = int(runtime.config.uploads.max_archive_bytes * 1.4) + 1024 * 1024
        raw = request.headers.get("content-length")
        if raw:
            try:
                size = int(raw)
            except ValueError:
                size = 0
            if size > limit:
                return JSONResponse(
                    errors.error_payload(
                        f"request body exceeds {limit} bytes",
                        error_type="invalid_request_error",
                        code="body_too_large",
                    ),
                    status_code=413,
                )
            return await call_next(request)

        if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await call_next(request)

        received = 0
        body_parts: list[bytes] = []
        async for chunk in request.stream():
            received += len(chunk)
            if received > limit:
                return JSONResponse(
                    errors.error_payload(
                        f"request body exceeds {limit} bytes",
                        error_type="invalid_request_error",
                        code="body_too_large",
                    ),
                    status_code=413,
                )
            body_parts.append(chunk)
        body = b"".join(body_parts)

        async def receive() -> dict[str, Any]:
            nonlocal body
            message = {"type": "http.request", "body": body, "more_body": False}
            body = b""
            return message

        return await call_next(Request(request.scope, receive))

    @app.middleware("http")
    async def studio_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if request.url.path.startswith(("/app", "/next")):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; connect-src 'self'; img-src 'self' data:; "
                "style-src 'self' 'unsafe-inline'; script-src 'self'; "
                "font-src 'self' data:; worker-src 'self' blob:; "
                "manifest-src 'self'; frame-ancestors 'none'",
            )
        return response

    @app.middleware("http")
    async def request_origin_guard(request: Request, call_next: Any) -> Any:
        if request.url.path in {"/healthz", "/health"}:
            return await call_next(request)
        violation = request_origin_error(
            runtime.config,
            request.headers.get("host"),
            request.headers.get("origin"),
        )
        if violation:
            return JSONResponse(
                errors.error_payload(
                    violation,
                    error_type="invalid_request_error",
                    code="origin_not_allowed",
                ),
                status_code=400,
            )
        return await call_next(request)

    attempts: dict[str, list[float]] = {}
    window_seconds = 60.0
    max_failures = 10

    @app.middleware("http")
    async def remote_auth(request: Request, call_next: Any) -> Any:
        password = runtime.config.server.password
        client = request.client.host if request.client else "unknown"
        proxied = bool(request.headers.get("x-forwarded-for"))
        remote = not is_loopback(client) or proxied
        if not password and not remote:
            return await call_next(request)
        if not password:
            return JSONResponse(
                errors.error_payload(
                    "remote or proxied requests require server.password",
                    error_type="authentication_error",
                    code="remote_password_required",
                ),
                status_code=403,
            )
        if request.url.path == "/healthz":
            return await call_next(request)
        now = time.monotonic()
        recent = [stamp for stamp in attempts.get(client, []) if now - stamp < window_seconds]
        if len(recent) >= max_failures:
            attempts[client] = recent
            return JSONResponse(
                errors.error_payload(
                    "too many failed authentication attempts; wait a minute",
                    error_type="authentication_error",
                    code="remote_auth_locked",
                ),
                status_code=429,
            )
        supplied = parse_basic_password(request.headers.get("authorization")) or ""
        if not hmac.compare_digest(supplied, password):
            recent.append(now)
            attempts[client] = recent
            return JSONResponse(
                errors.error_payload(
                    "authentication required",
                    error_type="authentication_error",
                    code="remote_auth_required",
                ),
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="Ops"'},
            )
        attempts[client] = recent
        return await call_next(request)

    @app.middleware("http")
    async def inbound_rate_limit(request: Request, call_next: Any) -> Any:
        path = request.url.path
        if path in {"/healthz", "/health"}:
            return await call_next(request)
        bucket = bucket_for(path, request.method)
        rule = runtime.rate_limit_rule(bucket) if bucket else None
        if rule is None:
            return await call_next(request)
        ip = client_ip(
            request, trust_x_forwarded_for=runtime.config.rate_limit.trust_x_forwarded_for
        )
        subject = ip
        token = request.cookies.get(runtime.config.auth.cookie_name)
        if token:
            try:
                session = runtime.auth.resolve_session(token)
            except Exception:
                session = None
            if session is not None:
                subject = f"user:{session.user.id}:ip:{ip}"
        try:
            allowed, remaining, retry_after = await runtime.rate_limiter.check(
                f"{bucket}:{subject}", rule
            )
        except Exception:
            if runtime.config.rate_limit.fail_open:
                return await call_next(request)
            return JSONResponse(
                errors.error_payload(
                    "rate limit backend unavailable",
                    error_type="rate_limit_error",
                    code="rate_limit_backend_unavailable",
                ),
                status_code=503,
            )
        if not allowed:
            return JSONResponse(
                errors.error_payload(
                    "rate limit exceeded; retry later",
                    error_type="rate_limit_error",
                    code="rate_limit_exceeded",
                ),
                status_code=429,
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(rule.limit),
                    "X-RateLimit-Remaining": str(remaining),
                    "X-RateLimit-Window": str(int(rule.window_seconds)),
                },
            )
        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(rule.limit))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        response.headers.setdefault("X-RateLimit-Window", str(int(rule.window_seconds)))
        return response

    return app
