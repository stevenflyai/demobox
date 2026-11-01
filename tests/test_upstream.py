"""Transport retry regressions: a lost response must not silently repeat billable work."""

import asyncio
from unittest.mock import patch

import httpx
import pytest

from demokit import Upstream, UpstreamError


ERRORS = [httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError]


@pytest.mark.parametrize("error", ERRORS)
@pytest.mark.parametrize("method,retry", [("POST", False), ("POST", True), ("GET", False), ("HEAD", False), ("PUT", True)])
def test_ambiguous_billable_requests_are_never_replayed(error, method, retry):
    async def check():
        calls = []

        async def provider(request):
            calls.append(request)
            if len(calls) == 1:
                raise error("Provider accepted request but its reply was lost", request=request)
            return httpx.Response(200, json={"ok": True})

        u = Upstream(1)
        await u.client.aclose()
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as u.client:
            with pytest.raises(UpstreamError):
                await u.send("https://mock.invalid/billable", method, body={"prompt": "test"}, retry=retry)
        assert len(calls) == 1

    asyncio.run(check())


def test_default_get_also_does_not_retry_a_billable_search():
    async def check():
        calls = []

        def provider(request):
            calls.append(request)
            raise httpx.ReadError("Reply lost", request=request)

        u = Upstream(1)
        await u.client.aclose()
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as u.client:
            with pytest.raises(UpstreamError):
                await u.send("https://mock.invalid/search")
        assert len(calls) == 1

    asyncio.run(check())


@pytest.mark.parametrize("method", ["GET", "HEAD", "get"])
def test_unbilled_reads_can_opt_into_one_retry_with_full_elapsed_time(method):
    async def check():
        calls = []

        async def provider(request):
            calls.append(request)
            if len(calls) == 1:
                raise httpx.ReadError("Stale pooled connection", request=request)
            return httpx.Response(200, text="ok")

        u = Upstream(1)
        await u.client.aclose()
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as u.client:
            with patch("demokit.upstream.time") as clock:
                clock.perf_counter.side_effect = lambda: [0, .1, .3][len(calls)]
                r = await u.send("https://mock.invalid/warm", method, retry=True)
        assert len(calls) == 2
        assert r.ok
        assert r.timing["totalMs"] == 300
        assert r.timing["retryMs"] == 100
        assert r.timing["responseMs"] == 200

    asyncio.run(check())


@pytest.mark.parametrize("error", ERRORS)
def test_opted_in_read_never_retries_more_than_once(error):
    async def check():
        calls = []

        def provider(request):
            calls.append(request)
            raise error("Still disconnected", request=request)

        u = Upstream(1)
        await u.client.aclose()
        async with httpx.AsyncClient(transport=httpx.MockTransport(provider)) as u.client:
            with pytest.raises(UpstreamError):
                await u.send("https://mock.invalid/warm", retry=True)
        assert len(calls) == 2

    asyncio.run(check())


def test_post_response_lost_on_a_real_reused_socket_is_sent_once():
    async def check():
        methods = []
        handlers = set()

        async def provider(reader, writer):
            task = asyncio.current_task()
            handlers.add(task)
            try:
                while True:
                    header = await reader.readuntil(b"\r\n\r\n")
                    method = header.split(b" ", 1)[0]
                    methods.append(method)
                    fields = dict(line.split(b":", 1) for line in header.split(b"\r\n")[1:] if b":" in line)
                    length = next((int(v) for k, v in fields.items() if k.lower() == b"content-length"), 0)
                    await reader.readexactly(length)
                    if method == b"POST":
                        return  # accepted the body; drop the connection before returning its result
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
                    await writer.drain()
            except asyncio.IncompleteReadError:
                pass
            finally:
                writer.close()
                await writer.wait_closed()
                handlers.discard(task)

        server = await asyncio.start_server(provider, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        u = Upstream(1)
        try:
            await u.send(f"http://127.0.0.1:{port}/warm")
            with pytest.raises(UpstreamError):
                await u.send(f"http://127.0.0.1:{port}/generate", "POST", body={"prompt": "one image"})
            assert methods == [b"GET", b"POST"]
        finally:
            await u.client.aclose()
            server.close()
            await server.wait_closed()
            if handlers:
                await asyncio.gather(*handlers)

    asyncio.run(check())
