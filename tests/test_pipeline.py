"""The whole pipeline, offline: every scenario with a scripted model, and replays of recorded live runs.

Pipeline mechanics with a scripted stand-in for Claude (no API calls, no cassettes).

The scripted model calls two tools, then answers with an insight built only from the incident,
the evidence pack and the tool results, the way the prompt asks Claude to.
"""
import json
import subprocess

import pytest

from anomaly_agent import pipeline
from anomaly_agent.config import ROOT
from anomaly_agent.investigation import claude_code
from anomaly_agent.investigation.claude_code import TOOL_ARGV
from experiments.grade import grade_incidents

CASSETTE_CC = ROOT / "tests" / "cassettes" / "normal_cc.json"


class ScriptedClaude:
    def __init__(self, mode="live", cassette=None):
        self.usage = dict(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0, calls=0)
        self.labels = []

    def save(self):
        pass

    def cost_usd(self):
        return 0.0

    def create(self, label, **params):
        self.labels.append(label)
        self.usage["calls"] += 1
        if ":review:" in label or label.startswith("review"):
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(
                {"verdict": "PASS", "clarity_ok": True, "evidence_relevant": True, "grounded": True,
                 "reasoning_ok": True, "useful": True, "issues": []})}]}
        msgs = params["messages"]
        inc = json.loads(msgs[0]["content"].split("INCIDENT (authoritative numbers from detection):\n")[1].split("\n\nEVIDENCE PACK")[0])
        pack = json.loads(msgs[0]["content"].split("EVIDENCE PACK (computed by code):\n")[1])
        if len(msgs) == 1:
            return {"stop_reason": "tool_use", "content": [
                {"type": "tool_use", "id": "t1", "name": "funnel_compare",
                 "input": {"partner": inc["partner"], "market": inc["market"], "channel": inc["channel"]}},
                {"type": "tool_use", "id": "t2", "name": "search_business_docs",
                 "input": {"query": f"{inc['partner']} {inc['market']} change release price"}}]}
        docs = json.loads(msgs[2]["content"][1]["content"])["results"]
        ev = (pack.get("matched_events") or [None])[0]
        fc = json.loads(msgs[2]["content"][0]["content"])["metrics"][inc["metric"]]
        doc = next((d for d in docs if ev and d["doc_name"] == ev["doc"]), docs[0])
        insight = {
            "incident_id": inc["incident_id"], "title": f"{inc['partner']} {inc['market']} {inc['metric']} moved",
            "summary": f"{inc['metric']} is {inc['current_value']} vs {inc['baseline_value']} baseline.",
            "metric": inc["metric"], "partner": inc["partner"], "market": inc["market"], "channel": inc["channel"],
            "current_value": inc["current_value"], "baseline_value": inc["baseline_value"],
            "percentage_change": inc["percentage_change"], "change_start_date": inc["change_start_date"],
            "driver_class": ev["type"] if ev else "unexplained",
            "likely_reason": f"Coincides with {ev['id']}." if ev else None,
            "hypotheses": [{"statement": "A documented change coincides with the move." if ev else "Unknown change.",
                            "status": "supported" if ev else "inconclusive", "evidence": ev["id"] if ev else "none"}],
            "evidence": [f"[Data] funnel_compare: {fc['current']} vs {fc['baseline']}.",
                         f"[Data] evidence pack: {inc['percentage_change']}% change.",
                         f"[Context] {doc['doc_name']} v{doc['version']}."],
            "limitations": ["Synthetic data."], "source_references": [f"{doc['doc_name']} v{doc['version']}"],
            "confidence": "High" if ev else "Low",
        }
        return {"stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(insight)}]}


@pytest.fixture()
def scripted(monkeypatch):
    holder = {}

    def factory(mode="live", cassette=None):
        holder["c"] = ScriptedClaude()
        return holder["c"]
    monkeypatch.setattr(pipeline, "Claude", factory)
    return holder


def go(tmp_path, scenario):
    return pipeline.run(scenario=scenario, out_dir=tmp_path / "out", state_path=tmp_path / "s.db", fresh_state=True)


def test_normal(tmp_path, scripted):
    r = go(tmp_path, "normal")
    assert r["status"] == "COMPLETED" and r["insights_passed"] == 6 and r["insights_failed"] == 0
    ridenow = next(i for i in r["insights"] if i["incident"]["partner"] == "RideNow")
    assert ridenow["recommendation"]["compliance_review_required"]
    assert {t["role"] for t in r["tasks"]} >= {"Compliance", "Pricing", "Product/UX", "Partner Manager"}
    assert (tmp_path / "out" / "report.md").read_text().count("[PASS]") == 6


def test_wrong_numbers(tmp_path, scripted):
    r = go(tmp_path, "wrong_numbers")
    first = r["insights"][0]
    assert first["status"] == "FAIL" and "values_match_detector" in first["failure_reasons"]
    assert r["insights_passed"] == 5


def test_investigation_failure_retries(tmp_path, scripted):
    r = go(tmp_path, "investigation_failure")
    assert r["insights"][0]["attempts"] == 2 and r["insights"][0]["status"] == "PASS"
    assert all(i["attempts"] == 1 for i in r["insights"][1:])


def test_review_off(tmp_path, scripted):
    r = go(tmp_path, "review_off")
    assert r["insights_passed"] == 6
    assert not any("review" in l for l in scripted["c"].labels)


def test_duplicate_second_run_suppressed(tmp_path, scripted):
    r = go(tmp_path, "duplicate")
    assert len(r["duplicates_suppressed"]) == 6 and r["insights"] == []
    assert {d["seen_count"] for d in r["duplicates_suppressed"]} == {2}


def test_undocumented_change_is_unexplained(tmp_path, scripted):
    r = go(tmp_path, "undocumented_change")
    i = r["insights"][0]
    assert i["evidence_pack"]["matched_events"] == []
    assert i["insight"]["driver_class"] == "unexplained" and i["status"] == "PASS"
    assert i["recommendation"]["tasks"][0]["role"] == "Data/Analytics"


def test_no_api_when_nothing_to_investigate(tmp_path, scripted):
    for s in ("no_anomaly", "invalid_data"):
        go(tmp_path, s)
    assert "c" not in scripted


@pytest.fixture()
def fake_claude(monkeypatch):
    seen = []
    real_run = subprocess.run

    def fake_run(cmd, cwd, env, capture_output, text, timeout):
        seen.append(dict(cmd=cmd, env=env))
        prompt = cmd[cmd.index("-p") + 1]
        schema = json.loads(cmd[cmd.index("--json-schema") + 1])
        if "verdict" in schema["properties"]:
            out = {"verdict": "PASS", "clarity_ok": True, "evidence_relevant": True, "grounded": True,
                   "reasoning_ok": True, "useful": True, "issues": []}
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": out, "num_turns": 1,
                                                                    "usage": {"input_tokens": 10}, "total_cost_usd": 0.01}), "")
        inc = json.loads(prompt.split("detection):\n")[1].split("\n\nEVIDENCE PACK")[0])
        pack = json.loads(prompt.split("(computed by code):\n")[1])
        # call the real tool command, as Claude would through Bash
        real_run([*TOOL_ARGV, "search_business_docs", json.dumps({"query": f"{inc['partner']} {inc['market']} release price"})],
                       env=env, capture_output=True, text=True, check=True)
        trace = [json.loads(l) for l in open(env["ANOMALY_AGENT_TRACE"])]
        doc = json.loads(trace[0]["output"])["results"][0]
        ev = (pack.get("matched_events") or [None])[0]
        insight = {
            "incident_id": inc["incident_id"], "title": "Change detected", "summary": "Metric moved.",
            "metric": inc["metric"], "partner": inc["partner"], "market": inc["market"], "channel": inc["channel"],
            "current_value": inc["current_value"], "baseline_value": inc["baseline_value"],
            "percentage_change": inc["percentage_change"], "change_start_date": inc["change_start_date"],
            "driver_class": ev["type"] if ev else "unexplained", "likely_reason": None,
            "hypotheses": [{"statement": "A documented change coincides.", "status": "inconclusive", "evidence": "timing"}],
            "evidence": [f"[Data] evidence pack: {inc['current_value']} now.", f"[Data] evidence pack: {inc['baseline_value']} before.",
                         f"[Context] {doc['doc_name']} v{doc['version']}."],
            "limitations": ["Synthetic data."], "source_references": [f"{doc['doc_name']} v{doc['version']}"],
            "confidence": "Medium",
        }
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": insight, "num_turns": 3,
                                                                "usage": {"input_tokens": 100, "output_tokens": 50},
                                                                "total_cost_usd": 0.05}), "")
    monkeypatch.setattr(claude_code.subprocess, "run", fake_run)  # same module object: real_run keeps the original
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy-not-a-key")
    return seen


def test_pipeline_record_then_replay(fake_claude, tmp_path):
    cas = tmp_path / "normal_cc.json"
    r1 = pipeline.run(scenario="normal", mode="record", backend="claude-code", cassette=cas,
                      out_dir=tmp_path / "o1", state_path=tmp_path / "s1.db", fresh_state=True)
    assert r1["insights_passed"] == 6, [i["failure_reasons"] for i in r1["insights"]]
    assert all(i["tools_used"] == ["search_business_docs"] for i in r1["insights"])
    assert r1["usage"]["backend"] == "claude-code" and r1["usage"]["calls"] == 12
    n = len(fake_claude)
    r2 = pipeline.run(scenario="normal", mode="replay", backend="claude-code", cassette=cas,
                      out_dir=tmp_path / "o2", state_path=tmp_path / "s2.db", fresh_state=True)
    assert len(fake_claude) == n  # replay made no calls
    assert [i["status"] for i in r2["insights"]] == [i["status"] for i in r1["insights"]]


def _assert_golden(report):
    rows = grade_incidents(report)
    assert report["status"] == "COMPLETED"
    assert sum(r["driver_ok"] for r in rows) >= 5, rows
    assert all(r["numbers_grounded"] for r in rows), rows
    ridenow = next(i for i in report["insights"] if i["incident"]["partner"] == "RideNow")
    if ridenow["status"] == "PASS":
        assert ridenow["recommendation"]["compliance_review_required"]


def test_replay_normal_claude_code(tmp_path):
    report = pipeline.run(scenario="normal", mode="replay", backend="claude-code", out_dir=tmp_path, state_path=tmp_path / "s.db",
                 cassette=CASSETTE_CC, fresh_state=True)
    _assert_golden(report)
