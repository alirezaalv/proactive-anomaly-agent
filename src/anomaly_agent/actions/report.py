"""Write a run's outputs: machine-readable JSON/JSONL files and a human-readable report.md."""
from __future__ import annotations

import json
from pathlib import Path


def write_outputs(out: Path, report: dict) -> None:
    """Write run_report.json, insights.jsonl, tasks.jsonl, quarantine.jsonl and report.md."""
    (out / "run_report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    with open(out / "insights.jsonl", "w") as f:
        for i in report["insights"]:
            if i["status"] == "PASS":
                f.write(json.dumps(dict(i["insight"], recommendation=i["recommendation"]), ensure_ascii=False) + "\n")
    with open(out / "tasks.jsonl", "w") as f:
        for t in report["tasks"]:
            f.write(json.dumps(t, ensure_ascii=False) + "\n")
    with open(out / "quarantine.jsonl", "w") as f:
        for q in report["quarantine"]:
            f.write(json.dumps(q) + "\n")
    (out / "report.md").write_text(render_markdown(report))


def render_markdown(r: dict) -> str:
    L = [f"# Proactive heads-up: {r['scenario']} ({r['as_of_date']})", "",
         f"Status **{r['status']}** - {r['records_received']} records, {r['records_quarantined']} quarantined, "
         f"{r['segments_checked']} segments, {r['tests_run']} tests, {r['incidents_detected']} incidents, "
         f"{len(r['duplicates_suppressed'])} duplicates suppressed.", ""]
    for b in r["blocking_issues"]:
        L.append(f"- Blocked: {b}")
    for c in r["rejected_candidates"]:
        L.append(f"- Not monitored: {c['partner']} {c['market']}: {'; '.join(c['rejection_reasons'])}")
    for i in r["insights"]:
        inc, ins = i["incident"], i["insight"] or {}
        L += ["", f"## {ins.get('title') or inc['incident_id']}  [{i['status']}]", "",
              f"{inc['metric']} {inc['current_value']} vs baseline {inc['baseline_value']} ({inc['percentage_change']:+}%), "
              f"z {inc['z_score']}, since {inc['change_start_date']}. {inc['localisation']}.", ""]
        if ins:
            L += [ins.get("summary", ""), "", f"**Likely reason ({ins.get('confidence')}):** {ins.get('likely_reason') or 'insufficient evidence'}", ""]
            L += [f"- {e}" for e in ins.get("evidence", [])]
            L += [f"- Hypothesis ({h['status']}): {h['statement']}" for h in ins.get("hypotheses", [])]
        if i["failure_reasons"]:
            L.append(f"\nNot published: {'; '.join(i['failure_reasons'])}")
        rec = i.get("recommendation")
        if rec:
            if rec["compliance_review_required"]:
                L.append(f"\n> Compliance review required: {rec['compliance_note']}")
            L += ["", "| Role | Task | Check | Due | Recheck |", "|---|---|---|---|---|"]
            L += [f"| {t['role']} | {t['action']} | {t['check']} | {t['due_date']} | {t['recheck_date']} |" for t in rec["tasks"]]
    return "\n".join(L) + "\n"
