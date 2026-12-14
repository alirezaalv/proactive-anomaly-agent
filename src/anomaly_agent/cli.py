"""Command line: anomaly-agent run --scenario normal [--record | --offline] [--no-evidence-pack]."""
from __future__ import annotations

import argparse
import json
import sys

from anomaly_agent.config import ROOT
from anomaly_agent.data.generate import SCENARIOS
from anomaly_agent.pipeline import run


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="anomaly-agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the pipeline once")
    r.add_argument("--scenario", default="normal", choices=sorted(SCENARIOS))
    g = r.add_mutually_exclusive_group()
    g.add_argument("--record", action="store_true", help="call Claude and save responses to tests/cassettes/")
    g.add_argument("--offline", action="store_true", help="replay saved responses (no API calls, no cost)")
    r.add_argument("--no-evidence-pack", action="store_true", help="ablation: Claude gets only the incident and tools")
    r.add_argument("--backend", default="api", choices=["api", "claude-code"],
                   help="api = Messages API (needs a key); claude-code = headless Claude Code on your claude.ai login")
    r.add_argument("--model", default=None, help="claude-code backend only: model alias or id (default from config)")
    r.add_argument("--keep-state", action="store_true", help="keep previously published insights (dedup across runs)")
    r.add_argument("--out", default=str(ROOT / "out"))
    t = sub.add_parser("tool", help="call one investigation tool (used by the Claude Code backend)")
    t.add_argument("name")
    t.add_argument("args", help="tool input as a JSON object")
    t.add_argument("--scenario", default="normal", choices=sorted(SCENARIOS))
    a = ap.parse_args(argv)
    if a.cmd == "tool":
        return _tool(a)

    mode = "record" if a.record else "replay" if a.offline else "live"
    name = a.scenario + ("_nopack" if a.no_evidence_pack else "") + ("_cc" if a.backend == "claude-code" else "")
    report = run(scenario=a.scenario, mode=mode, out_dir=a.out, cassette=ROOT / "tests" / "cassettes" / f"{name}.json",
                 use_pack=not a.no_evidence_pack, fresh_state=not a.keep_state, backend=a.backend, model=a.model)
    summary = {k: report.get(k) for k in ("status", "records_received", "records_quarantined", "segments_checked",
                                          "tests_run", "incidents_detected", "insights_passed", "insights_failed", "usage")}
    summary["duplicates_suppressed"] = len(report["duplicates_suppressed"])
    summary["tasks"] = len(report["tasks"])
    print(json.dumps(summary, indent=1))
    for i in report["insights"]:
        print(f"{i['status']:4} {i['incident']['incident_id']}  driver={(i['insight'] or {}).get('driver_class')}  "
              f"confidence={(i['insight'] or {}).get('confidence')}  failed={i['failure_reasons']}")
    print(f"Outputs in {a.out}/ (report.md, run_report.json, insights.jsonl, tasks.jsonl)")


def _tool(a) -> None:
    """Run one read-only tool on the scenario's validated data and print the JSON result.

    If ANOMALY_AGENT_TRACE is set, the call is appended to that file so the pipeline can check
    which numbers and documents Claude actually saw.
    """
    import os

    from anomaly_agent.config import settings
    from anomaly_agent.data.generate import generate
    from anomaly_agent.data.validate import validate
    from anomaly_agent.investigation.tools import Tools

    d = settings()["data"]
    v = validate(generate(end=d["data_end_date"], days=d["history_days"], seed=d["random_seed"],
                          scenario=SCENARIOS[a.scenario]), end=d["data_end_date"])
    try:
        args = json.loads(a.args)
        if not isinstance(args, dict):
            raise ValueError("not an object")
        from anomaly_agent.detection.detect import detect
        unreliable = {(c["partner"], c["market"]) for c in detect(v.records, v.as_of_date).rejected}
        out, is_err = Tools(v.records, d["data_end_date"], unreliable).call(a.name, args)
    except ValueError as e:
        args, out, is_err = a.args, json.dumps({"ok": False, "error": f"args must be a JSON object: {e}"}), True
    trace = os.environ.get("ANOMALY_AGENT_TRACE")
    if trace:
        with open(trace, "a") as f:
            f.write(json.dumps(dict(tool=a.name, input=args, output=out, is_error=is_err)) + "\n")
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
