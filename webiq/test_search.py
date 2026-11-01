"""Search, speed-test, date, and redaction regressions with isolated config and no external API calls."""

import asyncio
import importlib.util
import json
import os
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from demokit import Reply, UpstreamError

SECRET = 'review-secret+slash/value"sentinel'
ENV = {"JUDGE_MODEL": "mock-judge"}
for prefix in ("WEBIQ", "TAVILY", "EXA", "BRAVE", "PERPLEXITY", "PARALLEL", "SERPAPI", "MODEL", "MS_DECISION", "GPT_DECISION", "JEV"):
    ENV[prefix + "_API_KEY"] = SECRET
    ENV[prefix + "_BASE_URL"] = "https://mock.invalid"
SPEC = {"query": "Question", "topic": "web", "count": 3, "chars": 500, "market": "en-US"}
PROVIDERS = ("webiq", "tavily", "exa", "brave", "perplexity", "parallel-basic", "parallel-advanced", "serpapi")


def response(data, status=200, ms=10, headers=None):
    return Reply(status, json.dumps(data), {"totalMs": ms, "reused": True}, headers or {})


def fixture_data(provider, topic="web", count=4):
    rows = [{"title": f"Result {i}", "url": f"https://example.test/{i}", "content": f"Fact {i}. " + "evidence " * 100} for i in range(count)]
    if provider == "webiq":
        return {"newsResults" if topic == "news" else "webResults": [{**r, "lastUpdatedAt": "2026-10-30T10:00:00"} for r in rows]}
    if provider == "tavily":
        return {"results": rows, "usage": {"credits": 2}}
    if provider == "exa":
        return {"results": [{"title": r["title"], "url": r["url"], "highlights": [r["content"]]} for r in rows], "costDollars": {"total": 0.009}}
    if provider == "brave":
        rows = [{"title": r["title"], "url": r["url"], "description": r["content"]} for r in rows]
        return {"results": rows} if topic == "news" else {"web": {"results": rows}}
    if provider == "perplexity":
        return {"results": [{"title": r["title"], "url": r["url"], "snippet": r["content"]} for r in rows]}
    if provider.startswith("parallel"):
        return {"results": [{"title": r["title"], "url": r["url"], "excerpts": [r["content"]]} for r in rows]}
    return {"news_results" if topic == "news" else "organic_results": [{"title": r["title"], "link": r["url"], "snippet": r["content"]} for r in rows]}


@pytest.fixture
def harness():
    with patch.dict(os.environ, ENV, clear=True), patch("demokit.config.read_env_file"):
        spec = importlib.util.spec_from_file_location("webiq_search_test", Path(__file__).with_name("server.py"))
        server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(server)
    requests, replies = [], deque()

    async def send(url, method="GET", headers=None, body=None):
        requests.append((url, method, headers, body))
        result = replies.popleft()
        if isinstance(result, Exception):
            raise result
        return result

    server.send = send
    with TestClient(server.app, base_url="http://localhost") as client:
        yield SimpleNamespace(server=server, client=client, replies=replies, requests=requests)
    asyncio.run(server.upstream.client.aclose())


def post(h, route="search", provider="webiq", **spec):
    r = h.client.post(f"/api/{route}", json={"provider": provider, **SPEC, **spec})
    assert r.status_code == 200
    return r.json()


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("topic", ("web", "news"))
@pytest.mark.parametrize("count", (0, 4))
def test_provider_results_and_legitimate_empty_arrays(harness, provider, topic, count):
    h = harness
    h.replies.append(response(fixture_data(provider, topic, count)))
    data = post(h, provider=provider, topic=topic)
    assert data["ok"]
    assert len(data["results"]) == min(count, 3)
    assert all(r["content"].startswith(f"Fact {i}.") and len(r["content"]) <= 500 for i, r in enumerate(data["results"]))
    assert data["contextChars"] == sum(len(r["content"]) for r in data["results"])
    if count and provider == "webiq":
        assert data["results"][0]["date"] == "2026-10-30T10:00:00.000Z"
    if provider == "tavily":
        assert data["cost"] == 0.016
    if provider == "exa":
        assert data["cost"] == 0.009


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("route", ("search", "speedtest"))
@pytest.mark.parametrize("text", ("<html>Gateway login</html>", "null", '{"unexpected":true}'))
def test_bad_200_is_not_a_search_or_speed_sample(harness, provider, route, text):
    h = harness
    h.replies.append(Reply(200, text, {"totalMs": 1}))
    data = post(h, route, provider, runs=3)
    assert not data["ok"] and "Invalid search response" in data["error"]
    assert len(h.requests) == 1
    if route == "speedtest":
        assert data["latencies"] == [] and data["cost"] == 0


@pytest.mark.parametrize("rows", (None, {}, [None], [{"title": "No URL"}], [{"url": "javascript:alert(1)"}]))
def test_invalid_result_arrays_and_urls_are_not_silently_dropped(harness, rows):
    harness.replies.append(response({"webResults": rows}))
    assert not post(harness)["ok"]


@pytest.mark.parametrize("topic", ("web", "news"))
def test_serpapi_success_with_no_results_and_error_explanation(harness, topic):
    harness.replies.append(response({"search_metadata": {"status": "Success"}, "error": "Google hasn't returned any results for this query."}))
    data = post(harness, provider="serpapi", topic=topic)
    assert data["ok"] and data["results"] == []


@pytest.mark.parametrize("status", ("Processing", "Queued", "Error"))
def test_serpapi_incomplete_status_is_not_success(harness, status):
    harness.replies.append(response({"search_metadata": {"status": status}, "organic_results": []}))
    assert not post(harness, provider="serpapi")["ok"]


def test_brave_can_omit_an_empty_optional_result_section(harness):
    harness.replies.append(response({"type": "search", "query": {"original": "Question"}}))
    assert post(harness, provider="brave")["results"] == []


@pytest.mark.parametrize("failure", (response({"error": "Rate limited"}, 429, headers={"Retry-After": "30"}), UpstreamError("Connection dropped"), response({"unexpected": True})))
def test_partial_speed_failure_retains_samples_and_cost(harness, failure):
    h = harness
    h.replies.extend((response(fixture_data("webiq"), ms=100), response(fixture_data("webiq"), ms=11), failure))
    data = post(h, "speedtest", runs=3)
    assert not data["ok"] and data["latencies"] == [11]
    assert data["requestedRuns"] == 3 and data["cost"] == pytest.approx(0.014)
    assert len(h.requests) == 3
    if isinstance(failure, Reply) and failure.status == 429:
        assert data["retryAfterSeconds"] == 30


def test_speed_success_excludes_only_warmup_and_counts_its_cost(harness):
    harness.replies.extend(response(fixture_data("webiq"), ms=ms) for ms in (100, 10, 20, 30))
    data = post(harness, "speedtest", runs=3)
    assert data["ok"] and data["latencies"] == [10, 20, 30]
    assert data["requestedRuns"] == 3 and data["cost"] == pytest.approx(0.028)


def test_cooldown_is_shared_by_parallel_modes_and_does_not_replay(harness):
    h = harness
    h.replies.append(response({"error": "Rate limited"}, 429, headers={"retry-after": "30"}))
    assert post(h, provider="parallel-basic")["retryAfterSeconds"] == 30
    data = post(h, provider="parallel-advanced")
    assert not data["ok"] and 0 < data["retryAfterSeconds"] <= 30
    assert len(h.requests) == 1
    for key in h.server.account_cooldowns:
        h.server.account_cooldowns[key] = time.monotonic() - 1
    h.replies.append(response(fixture_data("parallel-advanced")))
    assert post(h, provider="parallel-advanced")["ok"]
    assert len(h.requests) == 2


def test_account_serialization_leaves_other_accounts_independent(harness):
    s = harness.server
    active, peak, calls = {}, {}, []

    async def send(url, method, headers, body):
        account = body
        active[account] = active.get(account, 0) + 1
        peak[account] = max(peak.get(account, 0), active[account])
        calls.append(sum(active.values()))
        await asyncio.sleep(0.01)
        active[account] -= 1
        return response({})

    async def run():
        await asyncio.gather(*(s.send_for_account("https://mock.invalid", key, body=key) for key in ("a", "a", "b", "b")))

    s.send = send
    asyncio.run(run())
    assert peak == {"a": 1, "b": 1}
    assert max(calls) == 2


@pytest.mark.parametrize("raw,expected", [("30", 30), ("1.5", 2), ("0", 0), ("-1", 0), ("", None), ("nan", None), ("invalid", None)])
def test_retry_after_seconds(harness, raw, expected):
    assert harness.server.retry_after_seconds(response({}, 429, headers={"Retry-After": raw})) == expected


def test_retry_after_http_date(harness):
    date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=90), usegmt=True)
    seconds = harness.server.retry_after_seconds(response({}, 429, headers={"retry-after": date}))
    assert 89 <= seconds <= 90


@pytest.mark.parametrize("zone", ("UTC", "Asia/Shanghai", "America/Los_Angeles"))
@pytest.mark.skipif(not hasattr(time, "tzset"), reason="tzset is unavailable on this platform")
def test_date_normalization_is_independent_of_server_timezone(harness, zone):
    try:
        with patch.dict(os.environ, {"TZ": zone}):
            time.tzset()
            assert harness.server.display_date("2026-10-30T23:30:00Z") == "2026-10-30T23:30:00.000Z"
            assert harness.server.display_date("2026-10-31T07:30:00+08:00") == "2026-10-30T23:30:00.000Z"
            assert harness.server.display_date("2026-10-30T23:30:00") == "2026-10-30T23:30:00.000Z"
            assert harness.server.display_date("2026-10-30") == "2026-10-30T00:00:00.000Z"
    finally:
        time.tzset()


@pytest.mark.parametrize("date", ("2026年13月1日", "2026年2月31日", "2026-02-31", "999999999999999999 days ago", "not-a-date", "9999-12-31T23:59:59-08:00"))
def test_invalid_dates_preserve_search_results(harness, date):
    harness.replies.append(response({"organic_results": [{"title": "Valid result", "link": "https://example.test/article", "snippet": "Useful fact", "date": date}]}))
    data = post(harness, provider="serpapi")
    assert data["ok"] and data["results"][0]["content"] == "Useful fact"
    assert data["results"][0]["date"] is None


@pytest.mark.parametrize("date", ("2 days ago", "2天前", "2日前", "vor 2 Tagen"))
def test_relative_dates_in_supported_markets(harness, date):
    parsed = datetime.fromisoformat(harness.server.display_date(date).replace("Z", "+00:00"))
    assert abs((datetime.now(timezone.utc) - parsed).total_seconds() - 2 * 86400) < 1


def test_invalid_primary_date_uses_valid_field_or_url(harness):
    s = harness.server
    picked = s.pick_date({"published": "invalid", "updated": "2026-10-30"}, [("published", "published"), ("updated", "updated")])
    assert picked == {"date": "2026-10-30T00:00:00.000Z", "dateKind": "updated"}
    q = s.Query(**SPEC)
    x = {"url": "https://example.test/2026/10/30/article", **s.pick_date({"date": "invalid"}, [("date", "published")])}
    assert s.result_of(x, q)["dateKind"] == "url"
    assert s.url_date("https://example.test/2026/02/31/article") is None
    assert s.url_date("https://example.test/2024/02/29/article")["date"].startswith("2024-02-29")


@pytest.mark.parametrize("prefix_length", (395, 480))
def test_credentials_are_redacted_before_truncation_in_wire_results_and_debug(harness, capsys, prefix_length):
    h = harness
    h.server.DEBUG = True
    h.replies.append(response({"webResults": [{"title": SECRET, "url": "https://example.test", "content": "x" * prefix_length + SECRET}],
                               "nested": {"api_key": "unknown-key", "url": "https://proxy.test?token=unknown-token"},
                               "echo": "https://proxy.test?api_key=" + quote(SECRET, safe="")}))
    data = post(h)
    captured = json.dumps(data) + capsys.readouterr().out
    for fragment in ("review-secret", "sentinel", "unknown-key", "unknown-token"):
        assert fragment not in captured
    assert data["contextChars"] == sum(len(r["content"]) for r in data["results"])


@pytest.mark.parametrize("failure", (response({"error": "Proxy URL https://proxy.test?api_key=" + quote(SECRET, safe="")}, 502),
                                     UpstreamError("Failed request with " + SECRET), Reply(502, "x" * 380 + SECRET, {"totalMs": 1})))
def test_error_responses_and_logs_redact_echoed_keys(harness, capsys, failure):
    harness.replies.append(failure)
    data = post(harness, provider="serpapi")
    assert not data["ok"]
    captured = json.dumps(data) + capsys.readouterr().out
    assert "review-secret" not in captured and "sentinel" not in captured
