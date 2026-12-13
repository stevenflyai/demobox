"""Decision answers and image verdicts are matched to what was asked, never guessed by position. No keys or network."""

import base64
import importlib.util
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from demokit import Reply

ROOT = Path(__file__).parents[1]
ENV = {f"{p}_{k}": v for p in ("GPT_DECISION", "MS_DECISION", "GPT_IMAGE") for k, v in (("BASE_URL", "https://mock.invalid"), ("API_KEY", "test-key"))}


def load(demo):
    with patch.dict(os.environ, {**ENV, "JUDGE_MODEL": "mock"}, clear=True), patch("demokit.config.read_env_file"):
        spec = importlib.util.spec_from_file_location(f"{demo}_test", ROOT / demo / "server.py")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {spec.name: module}):
            spec.loader.exec_module(module)
    return module


# ── decision ──

QUESTIONS = [{"name": n, "type": "yesno", "instructions": "?", "options": []} for n in ("is_fraud", "is_vip")]


def decide(answers, provider="openai"):
    server = load("decision")
    p = next(x for x in server.PROVIDERS if x.id == provider)
    return [(a["kind"], a.get("probability")) for a in server.normalize_answers(p, {"answers": answers}, QUESTIONS)]


def test_a_skipped_question_is_missing_not_its_neighbours_answer():
    assert decide([{"name": "is_vip", "probability": 0.97}]) == [("missing", None), ("yesno", 0.97)]
    assert decide({"is_vip": {"noul": 0.97}}, "microsoft") == [("missing", None), ("yesno", 0.97)]


def test_answers_in_another_order_follow_their_names():
    assert decide([{"name": "is_vip", "probability": 0.97}, {"name": "is_fraud", "probability": 0.1}]) == [("yesno", 0.1), ("yesno", 0.97)]


def test_position_is_used_only_for_a_complete_unnamed_list():
    assert decide([{"probability": 0.1}, {"probability": 0.97}]) == [("yesno", 0.1), ("yesno", 0.97)]
    assert decide([{"probability": 0.97}]) == [("missing", None)] * 2
    assert decide([{"name": "other", "probability": 0.1}, {"probability": 0.97}]) == [("missing", None)] * 2


@pytest.mark.parametrize("answers", (None, "text", [None, 3], {"is_vip": 1}))
def test_malformed_answers_are_missing(answers):
    assert decide(answers) == [("missing", None)] * 2


# ── images judge ──

def judge(grade, checks=("first", "second")):
    server = load("images")
    server.images["x"] = {"buf": b"\x89PNG", "mime": "image/png", "provider": "flare"}

    async def send(*args):
        return Reply(200, json.dumps({"output_text": json.dumps(grade)}), {"totalMs": 1})

    server.upstream.send = send
    with TestClient(server.app, base_url="http://localhost") as client:
        return client.post("/api/judge", json={"imageId": "x", "prompt": "p", "checks": list(checks)}).json()


def verdict(index, passed=True):
    return {"index": index, "pass": passed, "evidence": f"reason {index}"}


def test_a_skipped_requirement_is_not_graded():
    data = judge({"checks": [verdict(2)]})
    assert data["ok"] and data["checks"] == [None, {"pass": True, "reason": "reason 2"}]


def test_verdicts_in_another_order_follow_their_numbers():
    data = judge({"checks": [verdict(2, False), verdict(1)]})
    assert [c["pass"] for c in data["checks"]] == [True, False]


@pytest.mark.parametrize("indexes", ((0, 1), (1, 1), (1, 3), (None, 2), (True, 2)))
def test_unusable_numbering_is_an_error_not_a_guess(indexes):
    data = judge({"checks": [verdict(i) for i in indexes]})
    assert not data["ok"] and "numbered" in data["error"]


@pytest.mark.parametrize("passed", (None, "yes", 1))
def test_a_verdict_without_pass_or_fail_is_not_graded(passed):
    assert judge({"checks": [verdict(1, passed), verdict(2)]})["checks"][0] is None


def test_an_empty_checklist_is_not_sent_to_the_judge():
    assert judge(None, checks=()) == {"ok": True, "checks": []}


# ── images side by side ──

BUFS = {"flare": b"first", "mai27": b"second", "sunburst": b"third"}


def compare(score, ids=tuple(BUFS)):
    """Runs a comparison whose judge scores each image with score(name, pass number), whatever letter it was given."""
    server = load("images")
    server.images.update({k: {"buf": v, "mime": "image/png", "provider": k} for k, v in BUFS.items()})
    orders = []

    async def send(url, method, headers, body):
        content = body["input"][0]["content"]
        assert not any(k in json.dumps([p for p in content if p["type"] == "input_text"]) for k in server.images), "the judge must not learn the source"
        shown = [p["image_url"].split(",")[1] for p in content if p["type"] == "input_image"]
        order = [next(k for k, v in BUFS.items() if base64.b64encode(v).decode() == x) for x in shown]
        orders.append(order)
        graded = [{"label": "ABC"[i], "quality": score(name, len(orders)), "summary": name, "defects": []} for i, name in enumerate(order)]
        graded = [g for g in graded if g["quality"] != "skip"]
        return Reply(200, json.dumps({"output_text": json.dumps({"images": graded[::-1]})}), {"totalMs": 1})

    server.upstream.send = send
    with TestClient(server.app, base_url="http://localhost") as client:
        return client.post("/api/compare", json={"imageIds": list(ids), "prompt": "p"}).json(), orders


def test_images_are_compared_in_two_opposite_orders_and_averaged():
    points = {"flare": 9, "mai27": 4, "sunburst": 6}
    data, orders = compare(lambda name, n: points[name] + (n == 2))
    assert len(orders) == 2 and orders[0] == orders[1][::-1]
    assert {x["id"]: x["quality"] for x in data["images"]} == {"flare": 9.5, "mai27": 4.5, "sunburst": 6.5}
    assert all(x["notes"] == x["id"] and sorted(x["scores"]) == [points[x["id"]], points[x["id"]] + 1] for x in data["images"])


def test_a_single_image_is_scored_once():
    data, orders = compare(lambda *_: 7, ids=("mai27",))
    assert orders == [["mai27"]] and data["images"][0]["quality"] == 7


@pytest.mark.parametrize("bad", ("skip", None, 0, 11, "good"))
def test_a_pass_that_does_not_score_every_image_is_dropped_whole(bad):
    data, _ = compare(lambda name, n: bad if name == "flare" and n == 1 else 5)
    assert data["ok"] and all(x["scores"] == [5] for x in data["images"])
    data, _ = compare(lambda name, n: bad if name == "flare" else 5)
    assert not data["ok"] and "every image" in data["error"]


@pytest.mark.parametrize("ids", ((), ("flare", "flare"), ("flare", "gone"), (None,)))
def test_a_comparison_needs_different_images_still_on_the_server(ids):
    data, orders = compare(lambda *_: 5, ids=ids)
    assert not data["ok"] and not orders
