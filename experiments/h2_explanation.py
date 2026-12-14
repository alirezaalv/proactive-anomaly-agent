"""Experiment H2: does the pre-computed evidence pack improve Claude's explanations?

    python -m experiments.h2_explanation              live run via Claude Code (uses your plan's limits)
    python -m experiments.h2_explanation --backend api live run via the Claude API (billed per token)
    python -m experiments.h2_explanation --render      rebuild h2.md from h2.json, no model calls

Runs the normal scenario twice, recording cassettes: with the evidence pack, and with the pack
removed (Claude gets only the incident and the tools). Grades both against the golden set.
One run per arm: treat differences as indicative, not significant.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from anomaly_agent.config import ROOT
from anomaly_agent.pipeline import run
from experiments.grade import grade_incidents

OUT = ROOT / "experiments" / "results"


def run_h2(backend: str = "claude-code") -> None:
    import fcntl
    import tempfile
    (ROOT / "state").mkdir(exist_ok=True)
    lock = open(ROOT / "state" / ".h2.lock", "w")  # held until the process exits
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Another H2 run is already in progress; wait for it to finish.") from None
    tmp = Path(tempfile.mkdtemp(prefix="h2_state_"))  # each run gets its own dedup database
    arms = {}
    for name, use_pack in (("with_pack", True), ("no_pack", False)):
        suffix = "_cc" if backend == "claude-code" else ""
        cassette = ROOT / "tests" / "cassettes" / (f"normal{suffix}.json" if use_pack else f"normal_nopack{suffix}.json")
        report = run(scenario="normal", mode="record", out_dir=ROOT / "out" / f"h2_{name}",
                     state_path=tmp / f"h2_{name}.db", cassette=cassette, use_pack=use_pack, fresh_state=True,
                     backend=backend)
        arms[name] = dict(rows=grade_incidents(report), usage=report.get("usage"))
    (OUT / "h2.json").write_text(json.dumps(arms, indent=1))
    (OUT / "h2.md").write_text(h2_markdown(arms))
    print(h2_markdown(arms))


def h2_markdown(arms: dict) -> str:
    u = [arms[a]["usage"] or {} for a in ("with_pack", "no_pack")]
    L = ["# Experiment H2: evidence pack vs tools only (measured, live)", "",
         f"One live run per arm (n = 1), backend `{u[0].get('backend')}`, model `{u[0].get('model')}`. "
         "With 6 incidents and one run, small differences are not significant.",
         "Command: `python -m experiments.h2_explanation`.", "",
         "| Measure (6 golden incidents) | With evidence pack | Tools only |", "|---|---|---|"]

    def count(arm, key):
        return f"{sum(r[key] for r in arms[arm]['rows'])}/6"
    for label, key in (("Driver class correct", "driver_ok"), ("Key fact mentioned", "mentions_ok"),
                       ("Change event cited", "event_cited"), ("No ungrounded numbers", "numbers_grounded")):
        L.append(f"| {label} | {count('with_pack', key)} | {count('no_pack', key)} |")
    for arm in arms:
        arms[arm]["passed"] = sum(r["status"] == "PASS" for r in arms[arm]["rows"])
    L.append(f"| Published (all checks + reviewer PASS) | {arms['with_pack']['passed']}/6 | {arms['no_pack']['passed']}/6 |")
    for label, f in (("Avg tool calls", "tools"), ("Avg model turns", "turns")):
        vals = [sum((r[f] or 0) for r in arms[a]["rows"]) / 6 for a in ("with_pack", "no_pack")]
        L.append(f"| {label} | {vals[0]:.1f} | {vals[1]:.1f} |")
    def tok(x):
        return (f"{x.get('input_tokens', 0) + x.get('cache_read_input_tokens', 0) + x.get('cache_creation_input_tokens', 0):,}"
                f" in ({x.get('cache_read_input_tokens', 0):,} cache reads) / {x.get('output_tokens', 0):,} out")
    L.append(f"| Tokens, whole run (6 investigations + reviews) | {tok(u[0])} | {tok(u[1])} |")
    L.append(f"| API-equivalent cost, whole run (USD) | {u[0].get('approx_cost_usd')} | {u[1].get('approx_cost_usd')} |")
    if u[0].get("backend") == "claude-code":
        L.append("| Actually billed | nothing extra (Claude Code on a claude.ai plan; counts against its usage limits) | same |")
    L += ["", "Per incident:", "", "| Incident | Arm | Status | Driver (expected → got) | Confidence | Failed checks |",
          "|---|---|---|---|---|---|"]
    for arm in arms:
        for r in arms[arm]["rows"]:
            L.append(f"| {r['id']} | {arm} | {r['status']} | {r['driver_expected']} → {r['driver_got']} | "
                     f"{r['confidence']} | {', '.join(r['failed']) or '-'} |")
    return "\n".join(L) + "\n"


def main(argv: list[str]) -> None:
    if "--render" in argv:
        md = h2_markdown(json.loads((OUT / "h2.json").read_text()))
        (OUT / "h2.md").write_text(md)
        print(md)
    else:
        run_h2(argv[argv.index("--backend") + 1] if "--backend" in argv else "claude-code")


if __name__ == "__main__":
    main(sys.argv)
