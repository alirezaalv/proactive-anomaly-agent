"""Second opinion from Claude on insight quality. It can only add a FAIL, never remove one."""
from __future__ import annotations

import json

from anomaly_agent.investigation.claude_api import Claude
from anomaly_agent.investigation.prompts import REVIEWER_SYSTEM

REVIEW_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "clarity_ok", "evidence_relevant", "grounded", "reasoning_ok", "useful", "issues"],
    "properties": {
        "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
        "clarity_ok": {"type": "boolean"}, "evidence_relevant": {"type": "boolean"}, "grounded": {"type": "boolean"},
        "reasoning_ok": {"type": "boolean"}, "useful": {"type": "boolean"},
        "issues": {"type": "array", "items": {"type": "string"}},
    },
}


def review(claude: Claude, incident: dict, pack: dict, insight: dict, trace: list[dict], cfg: dict, label: str = "") -> dict:
    tool_text = "\n".join(f"{t['tool']}({json.dumps(t['input'])}) -> {t['output'][:12000]}" for t in trace)[:80000]
    user = (f"INCIDENT:\n{json.dumps(incident)}\n\nEVIDENCE PACK:\n{json.dumps(pack)}\n\n"
            f"TOOL RESULTS:\n{tool_text or '(none)'}\n\nINSIGHT TO REVIEW:\n{json.dumps(insight, indent=1)}")
    resp = claude.create(
        f"{label}review:{incident['incident_id']}",
        model=cfg["models"]["reviewer"], max_tokens=4000,
        system=REVIEWER_SYSTEM, thinking={"type": "adaptive"},
        output_config={"effort": cfg["models"]["reviewer_effort"], "format": {"type": "json_schema", "schema": REVIEW_SCHEMA}},
        messages=[{"role": "user", "content": user}],
    )
    if resp.get("stop_reason") == "refusal":
        return dict(verdict="UNKNOWN", issues=["reviewer refused"], error="refusal")
    text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return dict(verdict="UNKNOWN", issues=["reviewer output was not valid JSON"], error="bad json")
