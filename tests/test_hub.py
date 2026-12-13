"""Hub status and process control.

A slow demo must not look stopped or foreign, because the page then removes its frame and everything in it.
Start must run exactly one copy, also while a Stop is still in progress.
"""

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest

PORT = 3999
GOOD = {"ready": True, "problems": []}


@pytest.fixture
def hub():
    spec = importlib.util.spec_from_file_location("hub_test", Path(__file__).parents[1] / "hub/server.py")
    module = importlib.util.module_from_spec(spec)
    with patch("atexit.register"):
        spec.loader.exec_module(module)
    clock = SimpleNamespace(now=1000.0)
    module.time = SimpleNamespace(monotonic=lambda: clock.now)

    def probe(answer, ours=False, after=0):
        """One status check, `after` seconds later, of a port that answers with JSON or text, or raises."""
        clock.now += after

        def serve(request):
            if isinstance(answer, type):
                raise answer("mock", request=request)
            return httpx.Response(200, **({"text": answer} if isinstance(answer, str) else {"json": answer}))

        async def check():
            async with httpx.AsyncClient(transport=httpx.MockTransport(serve)) as module.probe_client:
                return await module.probe(PORT, ours)

        return asyncio.run(check())

    module.check = probe
    return module


SILENT = [httpx.ReadTimeout, httpx.ConnectTimeout, httpx.ReadError, "<html>500</html>"]


@pytest.mark.parametrize("silence", SILENT)
def test_one_missed_answer_keeps_the_last_status(hub, silence):
    hub.check(GOOD)
    assert hub.check(silence) == {"running": True, **GOOD, "stale": True}
    assert hub.check(GOOD) == {"running": True, **GOOD}


def test_a_demo_started_elsewhere_counts_as_foreign_only_after_the_grace_period(hub):
    hub.check(GOOD)
    assert hub.check(httpx.ReadTimeout).get("stale")
    assert hub.check(httpx.ReadTimeout, after=hub.GRACE_SECONDS - 1).get("stale")
    assert hub.check(httpx.ReadTimeout, after=2) == {"running": True, "foreign": True}


def test_recovering_restarts_the_grace_period(hub):
    hub.check(GOOD)
    hub.check(httpx.ReadTimeout)
    hub.check(GOOD, after=hub.GRACE_SECONDS - 1)
    assert hub.check(httpx.ReadTimeout, after=5).get("stale")


def test_the_hubs_own_live_process_is_never_foreign(hub):
    assert hub.check(httpx.ReadTimeout, ours=True) == {"running": False}  # still starting
    hub.check(GOOD, ours=True)
    hub.check(httpx.ReadTimeout, ours=True)
    assert hub.check(httpx.ReadTimeout, ours=True, after=600).get("stale")


def test_a_closed_port_is_stopped_at_once(hub):
    hub.check(GOOD)
    assert hub.check(httpx.ConnectError) == {"running": False}
    assert hub.check("another app") == {"running": True, "foreign": True}


def test_a_managed_demo_is_starting_until_its_first_answer(hub):
    demo = {"id": "x", "name": "X", "dir": "x", "port": PORT}
    child = hub.children["x"] = hub.Child(None, "running")

    async def status(live):
        async def probe(port, ours):
            assert ours
            return live
        with patch.object(hub, "probe", probe):
            return (await hub.demo_status(demo))["phase"]

    assert asyncio.run(status({"running": False})) == "starting"
    assert asyncio.run(status({"running": True, **GOOD})) == "running"
    assert asyncio.run(status({"running": False})) == "running"  # shutting down, not starting again
    child.phase = "exited"


# ───────────────────────── start and stop, with real processes ─────────────────────────

SLOW_TO_STOP = """
import signal, sys, time
def stop(*_):
    time.sleep({delay})
    sys.exit(0)
signal.signal(signal.SIGTERM, stop)
open("runs", "a").write("x")
print("localhost:1", flush=True)
while True:
    time.sleep(0.05)
"""


@pytest.fixture
def control(hub, tmp_path):
    """Runs an async scenario against a demo that needs `delay` seconds to shut down."""
    demo = {"id": "slow", "name": "Slow", "dir": "slow", "path": tmp_path, "port": PORT}

    async def closed(port, ours=False):
        await asyncio.sleep(0)
        return {"running": False}

    async def up():
        for _ in range(500):
            if hub.children["slow"].phase == "running":
                return
            await asyncio.sleep(0.02)
        pytest.fail("the demo did not start")

    def run(scenario, delay=0.5):
        (tmp_path / "server.py").write_text(SLOW_TO_STOP.format(delay=delay))

        async def main():
            try:
                with patch.object(hub, "probe", closed):
                    await scenario(demo, up)
            finally:
                child = hub.children.get("slow")
                if child and child.phase != "exited":
                    child.proc.kill()
                    await child.watcher

        asyncio.run(main())
        return len((tmp_path / "runs").read_text())

    return run


needs_signals = pytest.mark.skipif(sys.platform == "win32", reason="uses SIGTERM")


@needs_signals
def test_start_right_after_stop_starts_the_demo_again(hub, control):
    async def scenario(demo, up):
        await hub.start_demo(demo)
        await up()
        first = hub.children["slow"]
        assert hub.stop_demo("slow")
        assert (await hub.demo_status(demo))["phase"] == "stopping"
        assert await hub.start_demo(demo) == {"ok": True}
        assert first.phase == "exited" and hub.children["slow"] is not first
        await up()

    assert control(scenario) == 2


@needs_signals
def test_start_says_so_when_the_demo_will_not_stop(hub, control):
    async def scenario(demo, up):
        await hub.start_demo(demo)
        await up()
        hub.stop_demo("slow")
        result = await hub.start_demo(demo)
        assert not result["ok"] and "still stopping" in result["error"]

    hub.STOP_SECONDS = 0.1
    assert control(scenario, delay=5) == 1


@needs_signals
@pytest.mark.parametrize("stopping", [False, True])
def test_two_starts_at_once_run_one_copy(hub, control, stopping):
    async def scenario(demo, up):
        if stopping:
            await hub.start_demo(demo)
            await up()
            hub.stop_demo("slow")
        assert await asyncio.gather(*(hub.start_demo(demo) for _ in range(3))) == [{"ok": True}] * 3
        await up()

    assert control(scenario) == 1 + stopping
