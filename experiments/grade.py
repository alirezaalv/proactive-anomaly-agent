"""Grade a run report against tests/golden/expected.yaml (outcomes, not the path Claude took)."""
from __future__ import annotations

from pathlib import Path

import yaml

from anomaly_agent.config import ROOT

GOLDEN = ROOT / "tests" / "golden" / "expected.yaml"


def golden() -> dict:
    return yaml.safe_load(Path(GOLDEN).read_text())


def _text(ins: dict) -> str:
    parts = [ins.get("title", ""), ins.get("summary", ""), ins.get("likely_reason") or ""]
    parts += ins.get("evidence", []) + ins.get("source_references", [])
    parts += [h.get("statement", "") + " " + h.get("evidence", "") for h in ins.get("hypotheses", [])]
    return " ".join(parts).lower()


def grade_incidents(report: dict) -> list[dict]:
    rows = []
    by_id = {i["incident"]["incident_id"]: i for i in report["insights"]}
    for g in golden()["incidents"]:
        i = by_id.get(g["id"])
        ins = (i or {}).get("insight") or {}
        failed = (i or {}).get("failure_reasons", ["not investigated"])
        rows.append(dict(
            id=g["id"],
            status=(i or {}).get("status", "MISSING"),
            driver_expected=g["driver_class"], driver_got=ins.get("driver_class"),
            driver_ok=ins.get("driver_class") == g["driver_class"],
            mentions_ok=any(m.lower() in _text(ins) for m in g["must_mention"]),
            event_cited=g["event_id"].lower() in _text(ins) or any(
                g["event_id"] in r for r in ins.get("source_references", [])),
            numbers_grounded="numbers_grounded" not in failed,
            confidence=ins.get("confidence"),
            failed=failed, turns=(i or {}).get("turns"), tools=len((i or {}).get("tools_used", [])),
        ))
    return rows
