"""Step 3 - investigation: evidence pack contents and the locked-down Claude Code backend."""
import json
import subprocess
from pathlib import Path

import pytest
import yaml

from anomaly_agent.investigation import claude_code
from anomaly_agent.investigation.claude_code import TOOL_ARGV, TOOL_CMD, ClaudeCodeRunner
from anomaly_agent.investigation.evidence import build_pack

GOLD = yaml.safe_load((Path(__file__).parent / "golden" / "expected.yaml").read_text())


@pytest.mark.parametrize("g", GOLD["incidents"], ids=lambda g: g["id"])
def test_evidence_pack(world, g):
    v, r = world
    inc = next(i for i in r.incidents if i["incident_id"] == g["id"])
    pack = build_pack(v.records, inc, r.end)
    assert [e["id"] for e in pack["matched_events"]] == [g["event_id"]]
    if "funnel_driver" in g:
        share = pack["funnel_split"][f"{g['funnel_driver']}_share_pct"]
        assert share > 80, share


def test_rejected_segments_are_never_peers(world):
    v, r = world
    unreliable = {(c["partner"], c["market"]) for c in r.rejected}
    inc = next(i for i in r.incidents if i["partner"] == "ShopNest" and i["market"] == "NL")
    pack = build_pack(v.records, inc, r.end, unreliable)
    assert "BE" not in pack["peers"]["same_partner_other_markets"]
    assert "ShopNest BE" in pack["peers"]["excluded_unreliable_segments"]
    assert pack["since_change_start"]["window"].startswith(inc["change_start_date"])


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


def test_command_is_locked_down(fake_claude, world):
    v, r = world
    inc = r.incidents[0]
    ClaudeCodeRunner().investigate(inc, {"matched_events": []})
    cmd, env = fake_claude[0]["cmd"], fake_claude[0]["env"]
    assert cmd[cmd.index("--tools") + 1] == "Bash"
    assert cmd[cmd.index("--allowedTools") + 1] == f"Bash({TOOL_CMD}:*)"
    assert "--strict-mcp-config" in cmd and "--no-session-persistence" in cmd
    assert "ANTHROPIC_API_KEY" not in env  # always the Claude Code login, never an API key
