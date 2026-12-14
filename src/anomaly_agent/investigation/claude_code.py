"""Claude Code backend: run the investigator and reviewer through `claude -p` (headless Claude Code).

Why: it uses the Claude Code login on this machine. With a claude.ai plan (Pro/Max) that is covered
by the subscription's usage limits, so a run costs nothing extra; no API key is needed.

How it stays equivalent to the API backend:
- the same system prompt, incident and evidence pack;
- the same 4 read-only tools, exposed as ONE allowed command (`anomaly-agent tool <name> '<json>'`);
  every other Claude Code tool is switched off, and MCP servers and slash commands are not loaded;
- the same insight JSON schema, enforced with --json-schema;
- every tool call is written to a trace file, so the deterministic checks see exactly what Claude saw.
Modes: live, record (save results to a cassette), replay (no calls).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from anomaly_agent.investigation.claude_api import CassetteMismatch
from anomaly_agent.investigation.prompts import INVESTIGATOR_SYSTEM, REVIEWER_SYSTEM, investigator_user
from anomaly_agent.investigation.schema import INSIGHT_SCHEMA
from anomaly_agent.investigation.tools import TOOL_DEFS
from anomaly_agent.quality.reviewer import REVIEW_SCHEMA

# The one command Claude may run: this interpreter running the package CLI's "tool" subcommand.
TOOL_ARGV = [sys.executable, "-m", "anomaly_agent.cli", "tool"]
TOOL_CMD = " ".join(TOOL_ARGV)
TIMEOUT_S = 900


def _tool_help(scenario: str) -> str:
    lines = ["", "TOOLS. You have exactly one command available through the Bash tool. Run it as:",
             f"  {TOOL_CMD} <tool_name> '<JSON arguments>' --scenario {scenario}",
             "Put the JSON in single quotes. Run independent tool calls in parallel. Tools:"]
    for t in TOOL_DEFS:
        props = t["input_schema"]["properties"]
        args = ", ".join(f"{k}: {'|'.join(v['enum']) if 'enum' in v else v['type']}" for k, v in props.items())
        lines.append(f"- {t['name']}({args}): {t['description']}")
    lines.append("When you are done investigating, give the insight as your final structured answer.")
    return "\n".join(lines)


class ClaudeCodeRunner:
    def __init__(self, mode: str = "live", cassette: str | Path | None = None, model: str = "sonnet",
                 effort: str = "medium", reviewer_effort: str = "low", scenario: str = "normal"):
        assert mode in ("live", "record", "replay")
        self.mode, self.model, self.effort, self.reviewer_effort, self.scenario = mode, model, effort, reviewer_effort, scenario
        self.path = Path(cassette) if cassette else None
        self.calls: list[dict] = []
        self.usage = dict(backend="claude-code", model=model, calls=0, turns=0, input_tokens=0, output_tokens=0,
                          cache_read_input_tokens=0, cache_creation_input_tokens=0, api_equivalent_usd=0.0)
        self.saved = []
        if mode == "replay":
            if not self.path or not self.path.exists():
                raise FileNotFoundError(f"No cassette at {self.path}. Record one with --record.")
            self.saved = json.loads(self.path.read_text())["calls"]

    # --- one headless Claude Code call -------------------------------------------------------
    def _run(self, label: str, system: str, prompt: str, schema: dict, effort: str, tools: bool) -> dict:
        if self.mode == "replay":
            i = len(self.calls)
            if i >= len(self.saved) or self.saved[i]["label"] != label:
                raise CassetteMismatch(f"Call {i + 1} ({label}) was not recorded in {self.path.name}; re-record.")
            rec = self.saved[i]
        else:
            with tempfile.TemporaryDirectory() as tmp:
                trace_file = Path(tmp) / "trace.jsonl"
                env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
                env["ANOMALY_AGENT_TRACE"] = str(trace_file)
                cmd = ["claude", "-p", prompt, "--model", self.model, "--effort", effort,
                       "--system-prompt", system, "--json-schema", json.dumps(schema), "--output-format", "json",
                       "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"]
                if tools:
                    cmd += ["--tools", "Bash", "--allowedTools", f"Bash({TOOL_CMD}:*)"]
                else:
                    cmd += ["--tools", ""]
                p = subprocess.run(cmd, cwd=tmp, env=env, capture_output=True, text=True, timeout=TIMEOUT_S)
                try:
                    out = json.loads(p.stdout)
                except json.JSONDecodeError:
                    out = {"is_error": True, "result": (p.stdout or p.stderr)[-500:]}
                trace = [json.loads(l) for l in trace_file.read_text().splitlines()] if trace_file.exists() else []
            u = out.get("usage") or {}
            rec = dict(label=label, structured_output=out.get("structured_output"), is_error=out.get("is_error"),
                       error=None if not out.get("is_error") else str(out.get("result"))[:500],
                       num_turns=out.get("num_turns"), permission_denials=out.get("permission_denials") or [],
                       usage={k: u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                         "cache_creation_input_tokens")},
                       api_equivalent_usd=out.get("total_cost_usd") or 0.0, trace=trace)
        self.calls.append(rec)
        self.usage["calls"] += 1
        self.usage["turns"] += rec.get("num_turns") or 0
        for k, v in rec["usage"].items():
            self.usage[k] += v
        self.usage["api_equivalent_usd"] = round(self.usage["api_equivalent_usd"] + rec["api_equivalent_usd"], 4)
        return rec

    # --- the same interface the pipeline uses for the API backend -----------------------------
    def investigate(self, incident: dict, pack: dict, use_pack: bool = True, label: str = "") -> dict:
        user = investigator_user(incident, pack if use_pack else {"note": "no evidence pack in this run; use the tools"})
        rec = self._run(f"{label}investigate:{incident['incident_id']}", INVESTIGATOR_SYSTEM + "\n" + _tool_help(self.scenario),
                        user, INSIGHT_SCHEMA, self.effort, tools=True)
        insight = rec["structured_output"]
        error = None if insight else (rec.get("error") or "no structured output")
        if rec.get("permission_denials"):
            error = (error or "") + f" ({len(rec['permission_denials'])} blocked tool calls)"
        return dict(insight=insight, error=error, trace=rec["trace"], turns=rec.get("num_turns") or 0)

    def review(self, incident: dict, pack: dict, insight: dict, trace: list[dict], label: str = "") -> dict:
        tool_text = "\n".join(f"{t['tool']}({json.dumps(t['input'])}) -> {t['output'][:12000]}" for t in trace)[:80000]
        user = (f"INCIDENT:\n{json.dumps(incident)}\n\nEVIDENCE PACK:\n{json.dumps(pack)}\n\n"
                f"TOOL RESULTS:\n{tool_text or '(none)'}\n\nINSIGHT TO REVIEW:\n{json.dumps(insight, indent=1)}")
        rec = self._run(f"{label}review:{incident['incident_id']}", REVIEWER_SYSTEM, user, REVIEW_SCHEMA,
                        self.reviewer_effort, tools=False)
        return rec["structured_output"] or dict(verdict="UNKNOWN", issues=[rec.get("error") or "no review output"])

    def save(self) -> None:
        if self.mode == "record" and self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"calls": self.calls}, indent=1, ensure_ascii=False))

    def cost_usd(self) -> float:
        # what the same tokens would cost on the API; NOT billed when Claude Code uses a claude.ai plan
        return self.usage["api_equivalent_usd"]
