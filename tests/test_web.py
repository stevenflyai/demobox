"""Local HTTP/WebSocket access controls, shared page files, Stop, and loopback binding, without provider calls."""

import asyncio
import ipaddress
import re
from pathlib import Path

import pytest
from fastapi import Request, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from demokit import create_app, read_json, reply, while_connected
from demokit.web import _bind


@pytest.fixture
def client():
    app = create_app()
    calls = []

    @app.get("/api/config")
    async def config():
        return reply({"ready": True, "problems": []})

    @app.post("/api/run")
    async def run(request: Request):
        body = await read_json(request)
        calls.append(body)
        return reply({"ok": True})

    @app.post("/api/start")
    async def start():
        calls.append("start")
        return reply({"ok": True})

    @app.websocket("/live")
    async def live(ws: WebSocket):
        calls.append("websocket")
        await ws.accept()
        await ws.send_json({"ok": True})
        await ws.close()

    with TestClient(app, base_url="http://localhost:3000") as c:
        c.calls = calls
        yield c


@pytest.mark.parametrize("origin", [
    "https://untrusted.example", "http://localhost:3001", "https://localhost:3000",
    "http://127.0.0.1:3000", "null", "", "http://localhost:3000/",
    "http://localhost:3000@untrusted.example", "http://untrusted.example@localhost:3000",
    "http://localhost:3000/path", "http://localhost:3000#fragment",
    "http://localhost:invalid", "http://localhost:3000 http://untrusted.example",
])
def test_cross_origin_posts_never_reach_routes(client, origin):
    for path, kwargs in [("/api/run", {"json": {}}), ("/api/start", {})]:
        r = client.post(path, headers={"Origin": origin}, **kwargs)
        assert r.status_code == 403
        assert r.json()["error"]
    assert client.calls == []


@pytest.mark.parametrize("host", [
    "untrusted.example", "localhost.untrusted.example", "0.0.0.0:3000",
    "192.168.0.1:3000", "localhost:invalid", "", "localhost:3000/path",
    "untrusted.example@localhost:3000", "localhost:3000?query", "[::1",
])
def test_non_local_or_invalid_host_is_rejected_even_for_reads(client, host):
    assert client.get("/api/config", headers={"Host": host}).status_code == 403
    assert client.post("/api/start", headers={"Host": host}).status_code == 403
    assert client.calls == []


@pytest.mark.parametrize("headers", [
    [("Host", "localhost:3000"), ("Host", "untrusted.example")],
    [("Origin", "http://localhost:3000"), ("Origin", "http://untrusted.example")],
])
def test_duplicate_security_headers_are_rejected(client, headers):
    assert client.post("/api/start", headers=headers).status_code == 403
    assert client.calls == []


@pytest.mark.parametrize("base", [
    "http://localhost:3000", "http://127.0.0.1:3000", "http://[::1]:3000",
    "http://localhost", "https://localhost",
])
def test_same_origin_http_and_websocket_are_allowed(client, base):
    with TestClient(client.app, base_url=base) as c:
        assert c.post("/api/run", json={}, headers={"Origin": base}).json()["ok"]
        with c.websocket_connect(base.replace("http", "ws", 1) + "/live", headers={"Origin": base}) as ws:
            assert ws.receive_json()["ok"]


def test_local_cli_without_origin_and_hub_frame_navigation_are_allowed(client):
    assert client.get("/api/config").json()["ready"]
    assert client.get("/api/config", headers={"Sec-Fetch-Site": "same-site", "Sec-Fetch-Dest": "iframe"}).status_code == 200
    assert client.post("/api/run", json={}).json()["ok"]
    assert client.post("/api/start").json()["ok"]
    with client.websocket_connect("ws://localhost:3000/live") as ws:
        assert ws.receive_json()["ok"]


def test_cross_site_post_without_origin_is_rejected(client):
    assert client.post("/api/start", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.calls == []


@pytest.mark.parametrize("headers", [
    {"Origin": "https://untrusted.example"}, {"Origin": "http://localhost:3001"},
    {"Origin": "null"}, {"Host": "untrusted.example"}, {"Sec-Fetch-Site": "cross-site"},
    {"Origin": ""},
])
def test_foreign_websockets_are_rejected_before_accept(client, headers):
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("ws://localhost:3000/live", headers=headers):
            pytest.fail("WebSocket was accepted")
    assert error.value.code == 1008
    assert client.calls == []


@pytest.mark.parametrize("content_type", [None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data"])
def test_simple_request_content_types_cannot_call_json_routes(client, content_type):
    headers = {"Content-Type": content_type} if content_type else {}
    r = client.post("/api/run", content='{"prompt":"billable"}', headers=headers)
    assert r.status_code == 415
    assert client.calls == []


def test_json_with_charset_is_allowed(client):
    assert client.post("/api/run", content="{}", headers={"Content-Type": "application/json; charset=utf-8"}).json()["ok"]


@pytest.mark.parametrize("host", ["", "127.0.0.1", "localhost"])
def test_bind_stays_on_loopback(host):
    with _bind(host, 0) as sock:
        assert ipaddress.ip_address(sock.getsockname()[0]).is_loopback


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.0.1"])
def test_wildcard_and_lan_binds_are_refused(host):
    with pytest.raises(ValueError, match="must bind"):
        _bind(host, 0)


def test_fonts_and_shared_scripts_are_served_locally(client):
    css = client.get("/shared/fonts.css")
    assert css.status_code == 200
    files = re.findall(r"url\(([^)]+)\)", css.text)
    assert files and all(client.get(f"/shared/{f}").content[:4] == b"wOF2" for f in files)
    assert client.get("/shared/embed.js").status_code == 200


def test_no_page_waits_on_another_host():
    for page in Path(__file__).parents[1].glob("*/public/index.html"):
        html = page.read_text(encoding="utf-8")
        assert "/shared/fonts.css" in html, page
        assert not re.search(r"<(?:link|script)[^>]+(?:href|src)=.https?://", html), page


def drive(sent_before_leaving):
    """A route that makes ten billable calls, requested by a page that leaves during call number sent_before_leaving."""
    app = create_app()
    started, finished, status = [], [], []
    leave = asyncio.Event()

    async def billable(i):
        started.append(i)
        if i == sent_before_leaving:
            leave.set()
            await asyncio.sleep(5)
        await asyncio.sleep(0)
        finished.append(i)
        return i

    @app.post("/api/run")
    async def run(request: Request):
        await read_json(request)
        return reply({"calls": [await while_connected(request, billable(i)) for i in range(10)]})

    body = [{"type": "http.request", "body": b"{}", "more_body": False}]

    async def receive():
        if body:
            return body.pop()
        await leave.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            status.append(message["status"])

    scope = {"type": "http", "http_version": "1.1", "method": "POST", "scheme": "http", "path": "/api/run", "raw_path": b"/api/run",
             "query_string": b"", "headers": [(b"host", b"localhost:3000"), (b"content-type", b"application/json")],
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 3000)}
    return app(scope, receive, send), started, finished, status


def test_leaving_the_page_cancels_the_call_in_flight_and_sends_no_more():
    async def check():
        request, started, finished, status = drive(sent_before_leaving=2)
        await asyncio.wait_for(request, 2)
        assert started == [0, 1, 2] and finished == [0, 1]
        assert status == [499]

    asyncio.run(check())


def test_a_connected_page_gets_every_result():
    async def check():
        request, started, finished, status = drive(sent_before_leaving=None)
        await asyncio.wait_for(request, 2)
        assert finished == list(range(10)) and status == [200]

    asyncio.run(check())


def test_while_connected_passes_errors_through(client):
    async def fail():
        raise ValueError("upstream broke")

    @client.app.post("/api/fail")
    async def route(request: Request):
        try:
            await while_connected(request, fail())
        except ValueError as exc:
            return reply({"error": str(exc)})

    assert client.post("/api/fail").json() == {"error": "upstream broke"}
