"""The whole flow: generate -> validate -> detect -> dedup -> evidence -> investigate -> check -> review
-> playbook -> report. Plain code decides the order; Claude is called only to investigate and review."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from anomaly_agent.actions.dedup import Store
from anomaly_agent.actions.playbook import recommend
from anomaly_agent.actions.report import write_outputs
from anomaly_agent.config import ROOT, settings
from anomaly_agent.data.generate import SCENARIOS, generate, round2
from anomaly_agent.data.validate import validate
from anomaly_agent.detection.detect import detect
from anomaly_agent.investigation.claude_api import Claude, investigate
from anomaly_agent.investigation.claude_code import ClaudeCodeRunner
from anomaly_agent.investigation.evidence import build_pack
from anomaly_agent.investigation.tools import Tools
from anomaly_agent.quality.checks import run_checks
from anomaly_agent.quality.reviewer import review


def run(scenario: str = "normal", mode: str = "live", out_dir: str | Path = ROOT / "out",
        state_path: str | Path = ROOT / "state" / "insights.db", cassette: str | Path | None = None,
        seed: int | None = None, use_pack: bool = True, fresh_state: bool = False,
        backend: str = "api", model: str | None = None) -> dict:
    """backend: 'api' (Messages API, needs a key) or 'claude-code' (headless Claude Code on this machine's login)."""
    cfg = settings()
    sc = SCENARIOS[scenario]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if fresh_state and Path(state_path).exists():
        Path(state_path).unlink()
    store = None if sc.dry_run else Store(state_path)
    claude = None  # created lazily: runs with no incidents never touch the API
    passes = 2 if scenario == "duplicate" else 1
    report = None
    for p in range(passes):
        report, claude = _one_run(scenario, sc, cfg, mode, claude, cassette, store, seed, use_pack, backend, model,
                                  label=f"pass{p + 1}:")
    if claude:
        claude.save()
        report["usage"] = dict(claude.usage, approx_cost_usd=claude.cost_usd())
    write_outputs(out, report)
    return report


def _one_run(scenario, sc, cfg, mode, claude, cassette, store, seed, use_pack, backend, model, label):
    d = cfg["data"]
    run_id = "RUN-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    raw = generate(end=d["data_end_date"], days=d["history_days"], seed=seed or d["random_seed"], scenario=sc)
    v = validate(raw, end=d["data_end_date"], current_days=cfg["windows"]["current_days"],
                 baseline_days=cfg["windows"]["baseline_days"], max_invalid_ratio=d["max_invalid_ratio"],
                 max_age_days=d["max_data_age_days"])
    report = dict(run_id=run_id, scenario=scenario, as_of_date=v.as_of_date, records_received=v.records_received,
                  records_valid=len(v.records), records_quarantined=len(v.quarantine), invalid_ratio_pct=v.invalid_ratio_pct,
                  quarantine=[dict(record_id=q["record_id"], problems=q["problems"]) for q in v.quarantine],
                  blocking_issues=v.blocking_issues, segments_checked=0, tests_run=0, rejected_candidates=[],
                  incidents_detected=0, duplicates_suppressed=[], insights=[], tasks=[])
    if not v.valid:
        report["status"] = "VALIDATION_FAILED"
        return report, claude
    det = detect(v.records, v.as_of_date, cfg)
    report.update(segments_checked=det.segments_checked, tests_run=det.tests_run, rejected_candidates=det.rejected,
                  incidents_detected=len(det.incidents))
    todo = []
    for inc in det.incidents:
        if store and store.is_duplicate(inc):
            report["duplicates_suppressed"].append(dict(incident_id=inc["incident_id"], seen_count=store.mark_seen(inc, v.as_of_date)))
        else:
            todo.append(inc)
    if not det.incidents:
        report["status"] = "NO_ANOMALIES"
        return report, claude
    if todo and claude is None:
        if backend == "api":
            claude = Claude(mode=mode, cassette=cassette)
        else:
            m = cfg["models"]
            claude = ClaudeCodeRunner(mode=mode, cassette=cassette, model=model or m["claude_code"],
                                      effort=m["investigator_effort"], reviewer_effort=m["reviewer_effort"], scenario=scenario)
    unreliable = {(c["partner"], c["market"]) for c in det.rejected}
    tools = Tools(v.records, det.end, unreliable)
    for n, inc in enumerate(todo):
        pack = build_pack(v.records, inc, det.end, unreliable)
        attempts, errors, res = 0, [], None
        for attempt in (1, 2):  # one retry: a transient model or tool error should not drop an incident
            attempts = attempt
            if sc.simulate_investigation_failure and n == 0 and attempt == 1:
                errors.append("simulated investigation failure")
                continue
            if backend == "api":
                res = investigate(claude, tools, inc, pack, cfg, use_pack=use_pack, label=f"{label}a{attempt}:")
            else:
                res = claude.investigate(inc, pack, use_pack=use_pack, label=f"{label}a{attempt}:")
            if res["insight"]:
                break
            errors.append(res["error"])
        insight = res["insight"] if res else None
        trace = res["trace"] if res else []
        if insight and sc.simulate_wrong_numbers and n == 0:
            insight["current_value"] = round2(insight["current_value"] * 1.1)
        ctx = dict(pack=pack, tool_results=[t["output"] for t in trace],
                   retrieved_docs=sorted({h["doc_name"] for t in trace if t["tool"] == "search_business_docs" and not t["is_error"]
                                          for h in json.loads(t["output"]).get("results", [])}))
        checks = run_checks(insight, inc, ctx)
        rev = None
        if checks["passed"] and sc.enable_llm_review:
            rev = (review(claude, inc, pack, insight, trace, cfg, label=label) if backend == "api"
                   else claude.review(inc, pack, insight, trace, label=label))
        reasons = list(checks["failed"])
        if rev and rev.get("verdict") == "FAIL":
            reasons.append("reviewer: " + "; ".join(rev.get("issues") or ["FAIL"]))
        status = "PASS" if not reasons else "FAIL"
        rec = recommend(insight, inc, v.as_of_date) if status == "PASS" else None
        if status == "PASS" and store:
            store.publish(inc, insight, report["run_id"], v.as_of_date)
        report["insights"].append(dict(
            incident=inc, evidence_pack=pack, insight=insight, status=status, failure_reasons=reasons,
            checks=checks["results"], review=rev, attempts=attempts, attempt_errors=errors,
            tools_used=[t["tool"] for t in trace], turns=res["turns"] if res else 0, recommendation=rec))
        if rec:
            report["tasks"] += rec["tasks"]
    report["status"] = "COMPLETED"
    report["insights_passed"] = sum(i["status"] == "PASS" for i in report["insights"])
    report["insights_failed"] = sum(i["status"] == "FAIL" for i in report["insights"])
    return report, claude
