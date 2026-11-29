"""FastAPI entrypoint for the Marina challenge app (Option A: server.js)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http.middleware.error_handler import error_response, register_error_handlers
from http.middleware.rate_limit import RateLimitMiddleware
from http.middleware.session import session_middleware
from http.middleware.validate import http_error
from http.routes import admin, auth, bookmarks, comments, health, notes, profile, search, tags
from pathlib import Path
from typing import Any

import uvicorn
from config import default as config
from config import env
from db.client import open_db
from db.seeds.campus import seed_if_empty
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from workers.digest import start_worker, stop_worker

VERSION = "2.0.0"
PUBLIC_DIR = Path(__file__).with_name("public")
ASSET_TOKEN = "__ASSET_VERSION__"
HTML_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/admin": "admin.html",
    "/admin.html": "admin.html",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    start_worker(env.digest_interval_seconds)
    yield
    stop_worker()


class RequestContextMiddleware:
    """Attach a request id and enforce the JSON body byte limit.

    The id is stored in the ASGI scope state before any other middleware or
    route runs, so error envelopes and the 404 fallback can echo it. Bodies
    are buffered once and replayed downstream; an oversized body is rejected
    with the project's error envelope instead of a framework 413 page.
    """

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = request_id

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            total += len(chunk)
            if total > config.json_body_limit_bytes:
                response = error_response(413, "body_too_large", "Request body is too large.", request_id)
                await response(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        delivered = False

        async def replay() -> dict[str, Any]:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def create_app() -> FastAPI:
    """Build the Marina application with the Option A middleware order."""
    db = open_db()
    seed_if_empty(db)

    app = FastAPI(
        title="Marina",
        version=VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )

    # Starlette wraps middleware in reverse registration order. The request
    # context must be outermost, the asset shell handler next, then the rate
    # limiter, then sessions, so routes see a fully prepared request.
    app.middleware("http")(session_middleware)

    @app.middleware("http")
    async def asset_version_middleware(request: Request, call_next: Any) -> Any:
        filename = HTML_FILES.get(request.url.path) if request.method in ("GET", "HEAD") else None
        if filename is None:
            return await call_next(request)
        html = (PUBLIC_DIR / filename).read_text(encoding="utf-8").replace(ASSET_TOKEN, VERSION)
        return HTMLResponse(content="" if request.method == "HEAD" else html)

    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)

    register_error_handlers(app)

    app.include_router(auth.router)
    app.include_router(notes.router)
    app.include_router(search.router)
    app.include_router(comments.router)
    app.include_router(tags.router)
    app.include_router(bookmarks.router)
    app.include_router(profile.router)
    app.include_router(admin.router)
    app.include_router(health.router)

    # A path with the wrong HTTP method is still an unmatched path in Option
    # A. StaticFiles would answer 405, so catch those methods here and keep
    # the hand-built 404 envelope.
    @app.api_route(
        "/{path:path}",
        methods=["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"],
        include_in_schema=False,
    )
    def unmatched_method(path: str) -> None:
        raise http_error(404, "not_found", "No such route.")

    # Unmatched GET and HEAD paths fall through to this root mount;
    # StaticFiles raises a 404 that the registered handler renders as the
    # project's JSON envelope.
    app.mount("/", StaticFiles(directory=str(PUBLIC_DIR)))
    return app


if __name__ == "__main__":
    # nginx proxies /api to this fixed loopback target (owner decision Q8).
    uvicorn.run(create_app(), host="127.0.0.1", port=8081, log_level="info")
