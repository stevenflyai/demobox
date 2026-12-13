"""The FastAPI skeleton every DemoBox server shares: JSON errors, the static page, and a clear message for a busy port."""

import asyncio
import errno
import json
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
SHARED_DIR = Path(__file__).resolve().parent / "shared"  # fonts and scripts every page uses, served at /shared


def _local_origin(raw: str) -> tuple[str, str, int] | None:
    """Parse a local web origin without accepting credentials, paths, or malformed authorities."""
    if any(c.isspace() or ord(c) < 32 for c in raw):
        return None
    try:
        u = urlsplit(raw)
        port = u.port
    except ValueError:
        return None
    if (u.scheme not in ("http", "https") or u.hostname not in _LOCAL_HOSTS
            or u.username is not None or u.password is not None or u.path or u.query or u.fragment):
        return None
    return u.scheme, u.hostname, port if port is not None else (443 if u.scheme == "https" else 80)


class _LocalRequests:
    """Keep browser requests local, including WebSockets and DNS-rebinding Host headers."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        hosts, origins = headers.getlist("host"), headers.getlist("origin")
        scheme = "https" if scope.get("scheme") in ("https", "wss") else "http"
        target = _local_origin(f"{scheme}://{hosts[0]}") if len(hosts) == 1 else None
        mutating = scope["type"] == "websocket" or scope.get("method") not in ("GET", "HEAD", "OPTIONS")
        error = None
        if target is None:
            error = "Non-local or invalid Host refused"
        elif origins and (len(origins) != 1 or _local_origin(origins[0]) != target):
            error = "Cross-origin request refused"
        elif mutating and headers.get("sec-fetch-site") == "cross-site":
            error = "Cross-site request refused"
        if error:
            if scope["type"] == "websocket":
                # Closing before accept rejects the HTTP upgrade, before any provider connection.
                await send({"type": "websocket.close", "code": 1008, "reason": error})
            else:
                await reply({"ok": False, "error": error}, 403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def reply(obj, status: int = 200) -> JSONResponse:
    return JSONResponse(obj, status, headers={"Cache-Control": "no-store"})


class Disconnected(Exception):
    """The page went away (Stop, a closed tab, a reload) before its request finished."""


async def while_connected(request: Request, work):
    """Awaits work, an upstream call, but cancels it as soon as the page disconnects, so Stop also stops the spending.

    Call it after the body has been read. A call already on its way may still be billed; nothing after it is sent.
    """
    if await request.is_disconnected():
        work.close()
        raise Disconnected
    task = asyncio.ensure_future(work)
    gone = asyncio.ensure_future(_disconnect(request))
    try:
        await asyncio.wait({task, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not task.done():
            raise Disconnected
        return task.result()
    finally:
        for t in (task, gone):
            t.cancel()
        await asyncio.gather(task, gone, return_exceptions=True)


async def _disconnect(request: Request) -> None:
    while (await request.receive())["type"] != "http.disconnect":
        pass


def create_app(**kwargs) -> FastAPI:
    """A FastAPI app whose errors are {"error": message}, like every route's own failures."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, **kwargs)
    app.add_middleware(_LocalRequests)
    app.mount("/shared", _Page(directory=SHARED_DIR), name="shared")

    @app.exception_handler(Disconnected)
    async def stopped(request: Request, exc: Disconnected):
        print(f"{request.url.path} stopped: the page disconnected")
        return reply({"ok": False, "error": "Stopped"}, 499)  # nobody is left to read it

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return reply({"error": exc.detail}, exc.status_code)

    @app.exception_handler(Exception)
    async def crash(request: Request, exc: Exception):
        return reply({"error": str(exc) or type(exc).__name__}, 500)

    return app


async def read_json(request: Request, limit: int = 1_000_000) -> dict | None:
    """The request body as a JSON object, or None when it is anything else."""
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "Content-Type must be application/json")
    if int(request.headers.get("content-length") or 0) > limit:
        raise ValueError("Request body too large")
    body = await request.body()
    if len(body) > limit:
        raise ValueError("Request body too large")
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


class _Page(StaticFiles):
    """The page's files, revalidated on every load so an edited file shows on refresh."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def _bind(host: str, port: int) -> socket.socket:
    host = host or "127.0.0.1"
    if host not in _LOCAL_HOSTS:
        raise ValueError("DemoBox must bind to localhost, 127.0.0.1, or ::1")
    return socket.create_server((host, port), family=socket.AF_INET6 if host == "::1" else socket.AF_INET)


def serve(app: FastAPI, port: int, public_dir: Path, banner: list[str], *, host: str = "127.0.0.1",
          name: str = "The demo", port_setting: str = "set PORT in .env") -> None:
    """Serves public_dir at / behind the API routes, prints the banner, and runs until Ctrl-C."""
    sys.stdout.reconfigure(line_buffering=True)  # log lines reach a pipe or file as they happen
    app.mount("/", _Page(directory=public_dir, html=True), name="page")  # last, so API routes match first
    try:
        sock = _bind(host, port)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        print(f"\n  Port {port} is already in use. {name} may already be running at http://localhost:{port}", file=sys.stderr)
        print(f"  Stop the other process, or {port_setting} to use a different port.\n", file=sys.stderr)
        sys.exit(1)
    print("\n" + "\n".join(f"  {line}" for line in banner) + "\n", flush=True)
    config = uvicorn.Config(app, log_level="warning", ws_per_message_deflate=False, timeout_graceful_shutdown=3)
    uvicorn.Server(config).run(sockets=[sock])
