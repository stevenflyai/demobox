"""Relevance regressions with isolated configuration and mocked upstream responses; no keys or network required."""

import importlib.util
import json
import os
import re
from itertools import count
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from demokit import Reply

SERVER = Path(__file__).with_name("server.py")
ENV = {
    "MODEL_BASE_URL": "https://mock.invalid", "MODEL_API_KEY": "test-key", "JUDGE_MODEL": "mock-model",
    "MS_DECISION_BASE_URL": "https://mock.invalid", "MS_DECISION_API_KEY": "test-key",
    "GPT_DECISION_BASE_URL": "https://mock.invalid", "GPT_DECISION_API_KEY": "test-key", "JEV_API_KEY": "test-key",
}
_fresh = count()


def documents(request: dict) -> list[dict]:
    """Every [n] document in the judge's input, graded 3 when it holds the answer and 0 otherwise."""
    parts = re.split(r"(?=^\[\d+\] )", request["input"], flags=re.M)
    return [{"n": int(re.match(r"\[(\d+)\]", p)[1]), "grade": 3 if "ANSWER_PRESENT" in p else 0} for p in parts if re.match(r"\[\d+\] ", p)]


def sets(request: dict) -> dict[str, list[int]]:
    """The document numbers in each lettered set of the LLM judge's input."""
    return {m[1]: [int(n) for n in re.findall(r"\d+", m[2])] for m in re.finditer(r"^Set ([A-Z]): (.+)$", request["input"], flags=re.M)}


def llm_reply(request, transform=lambda entries: entries, transform_sets=lambda entries: entries):
    """Grades a set by its best document, like a judge that finds no gaps to fill."""
    found = documents(request)
    best = {d["n"]: d["grade"] for d in found}
    return {"output_text": json.dumps({
        "grades": transform(found),
        "sets": transform_sets([{"set": letter, "grade": max(best[n] for n in ns)} for letter, ns in sets(request).items()]),
    })}


def decision_reply(request, transform=lambda entries: entries):
    questions = request["questions"]
    names = [q["name"] for q in questions] if isinstance(questions, list) else list(questions)
    entries = transform([{"name": name, "type": "score", "probabilities": [0, 0, 0, 1]} for name in names])
    return {"answers": entries if isinstance(questions, list) else {e["name"]: e for e in entries}}


class Harness:
    """A fresh copy of the server, configured only by ENV, with every upstream call answered by reply(request)."""

    def __init__(self, reply=llm_reply):
        with mock.patch.dict(os.environ, ENV, clear=True), mock.patch("demokit.config.read_env_file"):
            spec = importlib.util.spec_from_file_location(f"webiq_server_{next(_fresh)}", SERVER)
            self.server = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.server)
        self.requests = []

        async def send(url, method="GET", headers=None, body=None):
            self.requests.append(body)
            return Reply(200, json.dumps(reply(body)), {"totalMs": 1})

        self.server.send = send
        self.client = TestClient(self.server.app, base_url="http://localhost")

    def grade(self, lanes, judge="llm") -> dict:
        response = self.client.post("/api/relevance", json={"judge": judge, "question": "What is the answer?", "lanes": lanes})
        assert response.status_code == 200
        return response.json()


def source(index, **overrides):
    return {"title": f"Result {index}", "url": f"https://example.test/{index}", "content": f"Fact {index} ANSWER_PRESENT", **overrides}


DEFAULT_LANES = [{"id": "lane", "sources": [source(i) for i in (1, 2, 3)]}]


def assert_failed(result):
    """A failed grading has no lanes, so the page shows no relevance score rather than a wrong one."""
    assert result["ok"] is False
    assert "lanes" not in result
    assert result["error"]


def grades(result, lane="lane"):
    return [item["grade"] for item in result["lanes"][lane]]


def test_shared_prefixes_do_not_merge_different_evidence_in_either_provider_order():
    prefix = "Shared introduction. " * 20
    poor = {"id": "poor", "sources": [source(1, content=f"{prefix}No answer")]}
    good = {"id": "good", "sources": [source(1, content=f"{prefix}ANSWER_PRESENT")]}
    for lanes in ([poor, good], [good, poor]):
        result = Harness().grade(lanes)
        assert result["documents"] == 2
        assert result["lanes"]["poor"][0]["grade"] == 0
        assert result["lanes"]["good"][0]["grade"] == 3
    other_page = {**good["sources"][0], "url": "https://example.test/other"}
    distinct = Harness().grade([{"id": "lane", "sources": [poor["sources"][0], other_page]}])
    assert distinct["lanes"]["lane"] == [{"grade": 0}, {"grade": 3}]


def test_identical_evidence_shares_a_grade_across_normalized_urls():
    result = Harness().grade([
        {"id": "first", "sources": [source(1, url="https://www.example.test/1/?utm_source=test#part")]},
        {"id": "second", "sources": [source(1)]},
    ])
    assert result["documents"] == 1
    assert result["lanes"]["first"] == result["lanes"]["second"]


@pytest.mark.parametrize("overrides", [
    {"title": "Different title"},
    {"date": "2026-10-28"},
    {"dateKind": "crawled"},
    {"dateKind": "url", "dateMonth": True},
    {"content": "FACT 1 ANSWER_PRESENT"},
], ids=["title", "date", "dateKind", "datePrecision", "case"])
def test_any_difference_is_preserved_across_providers(overrides):
    original = source(1, date="2026-10-27", dateKind="published")
    result = Harness().grade([{"id": "first", "sources": [original]}, {"id": "second", "sources": [{**original, **overrides}]}])
    assert result["documents"] == 2


def test_repeated_urls_and_full_excerpts_within_a_provider_score_zero():
    original = source(1)
    result = Harness().grade([{"id": "lane", "sources": [original, {**original, "content": "Another excerpt"}, {**original, "url": "https://other.test/copy"}]}])
    assert result["lanes"]["lane"] == [{"grade": 3}, {"grade": 0, "dup": True}, {"grade": 0, "dup": True}]


def test_an_empty_result_set_needs_no_judge():
    harness = Harness()
    result = harness.grade([{"id": "lane", "sources": []}])
    assert result["ok"] is True
    assert result["lanes"]["lane"] == []
    assert harness.requests == []


INVALID_LLM = {
    "empty": lambda entries: [],
    "missing": lambda entries: entries[:1],
    "duplicate": lambda entries: [*entries, entries[0]],
    "unknown": lambda entries: [{**e, "n": 999} for e in entries],
    "string document number": lambda entries: [{**e, "n": str(e["n"])} for e in entries],
    "out of range": lambda entries: [{**e, "grade": 99} for e in entries],
    "negative": lambda entries: [{**e, "grade": -1} for e in entries],
    "fractional": lambda entries: [{**e, "grade": 1.5} for e in entries],
    "numeric string": lambda entries: [{**e, "grade": "3"} for e in entries],
    "null": lambda entries: [{**e, "grade": None} for e in entries],
    "missing grade": lambda entries: [{"n": e["n"]} for e in entries],
    "malformed entry": lambda entries: [None, *entries[1:]],
    "wrong structure": lambda entries: {},
}


@pytest.mark.parametrize("transform", INVALID_LLM.values(), ids=INVALID_LLM.keys())
def test_invalid_llm_grades_fail_without_a_score(transform):
    assert_failed(Harness(lambda request: llm_reply(request, transform)).grade(DEFAULT_LANES))


def test_valid_llm_grades_0_through_3_are_preserved():
    harness = Harness(lambda request: llm_reply(request, lambda entries: [{**e, "grade": e["n"] - 1} for e in entries]))
    result = harness.grade([{"id": "lane", "sources": [source(i) for i in (1, 2, 3, 4)]}])
    assert result["ok"] is True
    assert sorted(grades(result)) == [0, 1, 2, 3]


INVALID_DECISIONS = {
    "empty": lambda entries: [],
    "missing": lambda entries: entries[:1],
    "unknown": lambda entries: [*entries, {**entries[0], "name": "doc999"}],
    "refusal": lambda entries: [{**e, "type": "refusal"} for e in entries],
    "zero probabilities": lambda entries: [{**e, "probabilities": [0, 0, 0, 0]} for e in entries],
    "negative probability": lambda entries: [{**e, "probabilities": [-1, 0, 0, 1]} for e in entries],
    "incomplete probabilities": lambda entries: [{**e, "probabilities": [0, 1]} for e in entries],
    "out-of-range score": lambda entries: [{**e, "probabilities": None, "score": 99} for e in entries],
}
VALID_DECISIONS = {
    "array": {"probabilities": [0.1, 0.2, 0.3, 0.4]},
    "map": {"probabilities": {"0": 0.1, "1": 0.2, "2": 0.3, "3": 0.4}},
    "values": {"probabilities": [{"value": i, "probability": p} for i, p in enumerate([0.1, 0.2, 0.3, 0.4])]},
    "labels": {"probabilities": [{"label": str(i), "probability": p} for i, p in enumerate([0.1, 0.2, 0.3, 0.4])]},
    "score": {"probabilities": None, "score": 2.8},
}
JUDGES = ["microsoft", "openai", "jev"]


@pytest.mark.parametrize("judge", JUDGES)
@pytest.mark.parametrize("transform", INVALID_DECISIONS.values(), ids=INVALID_DECISIONS.keys())
def test_invalid_decision_answers_fail_without_a_score(judge, transform):
    assert_failed(Harness(lambda request: decision_reply(request, transform)).grade(DEFAULT_LANES, judge))


@pytest.mark.parametrize("judge", JUDGES)
@pytest.mark.parametrize("answer", VALID_DECISIONS.values(), ids=VALID_DECISIONS.keys())
def test_decision_judges_accept_every_answer_shape(judge, answer):
    harness = Harness(lambda request: decision_reply(request, lambda entries: [{**e, **answer} for e in entries]))
    result = harness.grade(DEFAULT_LANES, judge)
    assert result["ok"] is True
    assert grades(result) == [3, 3, 3]


@pytest.mark.parametrize("judge", JUDGES)
def test_decision_judges_validate_all_parallel_batches_before_scoring(judge):
    lanes = [{"id": f"lane{lane}", "sources": [source(lane * 10 + i) for i in range(10)]} for lane in range(3)]
    valid = Harness(decision_reply)
    result = valid.grade(lanes, judge)
    assert result["ok"] is True
    assert [len(r["questions"]) for r in valid.requests] == [20, 10, 3]  # two batches of documents, then the three sets
    assert result["documents"] == 30
    assert result["answers"] == {"lane0": 3, "lane1": 3, "lane2": 3}
    assert all(item["grade"] == 3 for items in result["lanes"].values() for item in items)

    # The 10-question batch drops an answer; the 20-question batch is fine. The whole grading must fail.
    invalid = Harness(lambda request: decision_reply(request, lambda entries: entries[1:] if len(entries) == 10 else entries))
    assert_failed(invalid.grade(lanes, judge))


def test_gpt_decisions_rejects_duplicate_answer_names():
    assert_failed(Harness(lambda request: decision_reply(request, lambda entries: [*entries, entries[0]])).grade(DEFAULT_LANES, "openai"))


# ── each service's results read together ──

def answer_lanes():
    """One useful lane, one useless lane, one empty lane."""
    return [{"id": "good", "sources": [source(1), source(2, content="Nothing here")]},
            {"id": "poor", "sources": [source(3, content="Nothing here")]}, {"id": "empty", "sources": []}]


@pytest.mark.parametrize("judge,reply", [("llm", llm_reply), *((j, None) for j in JUDGES)])
def test_every_judge_also_grades_each_services_results_together(judge, reply):
    def decisions(request):
        text = request.get("state") or request["input"]
        useful = {d["n"] for d in documents({"input": text}) if d["grade"] == 3}
        level = lambda name: 2 if name.startswith("set") else 3 if int(name[3:]) in useful else 0  # noqa: E731
        return decision_reply(request, lambda entries: [{**e, "probabilities": [float(i == level(e["name"])) for i in range(4)]} for e in entries])

    result = Harness(reply or decisions).grade(answer_lanes(), judge)
    assert result["ok"] is True
    assert result["answers"] == {"good": 3 if judge == "llm" else 2, "poor": 0, "empty": 0}


def test_a_set_without_a_useful_document_answers_nothing_whatever_the_judge_says():
    generous = Harness(lambda request: llm_reply(request, transform_sets=lambda entries: [{**e, "grade": 3} for e in entries]))
    assert generous.grade(answer_lanes())["answers"] == {"good": 3, "poor": 0, "empty": 0}


INVALID_SETS = {
    "absent": lambda entries: None,
    "missing": lambda entries: entries[1:],
    "duplicate": lambda entries: [*entries, entries[0]],
    "unknown": lambda entries: [{**e, "set": "Z"} for e in entries],
    "out of range": lambda entries: [{**e, "grade": 4} for e in entries],
    "unhashable": lambda entries: [{**e, "set": [e["set"]]} for e in entries],
}


@pytest.mark.parametrize("transform", INVALID_SETS.values(), ids=INVALID_SETS.keys())
def test_invalid_set_grades_fail_without_a_score(transform):
    assert_failed(Harness(lambda request: llm_reply(request, transform_sets=transform)).grade(answer_lanes()))


@pytest.mark.parametrize("judge", JUDGES)
def test_a_decision_judge_failing_on_the_sets_fails_the_run(judge):
    def reply(request):
        names = [q["name"] for q in request["questions"]] if isinstance(request["questions"], list) else list(request["questions"])
        return decision_reply(request, (lambda entries: entries[1:]) if names[0].startswith("set") else (lambda entries: entries))
    assert_failed(Harness(reply).grade(DEFAULT_LANES, judge))


def test_service_names_never_reach_the_judge():
    harness = Harness()
    harness.grade([{"id": "webiq", "sources": [source(1)]}, {"id": "tavily", "sources": [source(2)]}])
    assert not re.search("webiq|tavily", json.dumps(harness.requests), re.I)


# ── decision judges have a size limit ──

@pytest.mark.parametrize("text,k", [("ANSWER_PRESENT plain words " * 150, 10), ("ANSWER_PRESENT 中文内容" * 100, 5), ("ANSWER_PRESENT " + "中文内容" * 1000, 10)],
                         ids=["long English", "Chinese", "longest Chinese"])
def test_large_inputs_are_split_to_fit_and_every_document_is_graded_whole(text, k):
    harness = Harness(decision_reply)
    lanes = [{"id": f"lane{lane}", "sources": [source(lane * 10 + i, content=f"{lane}-{i} {text}") for i in range(k)]} for lane in range(8)]
    result = harness.grade(lanes, "jev")
    assert result["ok"] is True and result["documents"] == 8 * k
    assert set(result["answers"].values()) == {3}
    estimate, limit = harness.server.estimate_tokens, harness.server.DECISION_TOKENS
    for request in harness.requests:
        assert estimate(request["state"]) + len(request["questions"]) * harness.server.QUESTION_TOKENS <= limit * 1.02
        graded = [int(name[3:]) for name in request["questions"] if name.startswith("doc")]
        shown = {int(p[1:p.index("]")]): p for p in re.split(r"(?=^\[\d+\] )", request["state"], flags=re.M)[1:]}
        assert all("…" not in shown[n] for n in graded)  # only the other documents are shortened
        assert not graded or len(shown) == 8 * k  # every document is still there for comparison


@pytest.mark.parametrize("status,message", [
    (400, '{"detail":{"error_type":"max_tokens_exceeded"}}'),
    (422, "invalid model request: Question prompt exceeds the 32768-token context limit including the decision token"),
])
def test_a_size_limit_error_says_what_to_change(status, message):
    harness = Harness()

    async def send(*args, **kwargs):
        return Reply(status, json.dumps({"error": {"message": message}}), {"totalMs": 1})

    harness.server.send = send
    result = harness.grade(DEFAULT_LANES, "jev")
    assert_failed(result)
    assert "too long" in result["error"] and "Results" in result["error"] and "_MODEL" not in result["error"]


def test_the_rules_define_the_past_week_as_the_last_seven_days():
    server = Harness().server
    for rules in (server.RELEVANCE_INSTRUCTIONS, server.decision_instructions(1)):
        assert re.search("past week.+seven days up to", rules)
