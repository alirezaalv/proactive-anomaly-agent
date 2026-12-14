"""Experiment H1: does our detector beat standard detectors on synthetic data with known answers?

    python -m experiments.h1_detection        (offline, about 2 minutes, no API calls)

Writes experiments/results/h1.md and h1.json exactly as measured.
Data: the generator includes weekday effects, a slow trend and extra day-to-day rate noise
(overdispersion), so no detector gets an artificially easy task.
"""
from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path

from anomaly_agent.config import settings
from anomaly_agent.data.generate import Scenario, generate
from anomaly_agent.data.validate import validate
from anomaly_agent.detection.detect import detect
from experiments.baselines import BASELINES

OUT = Path(__file__).parent / "results"
NOISE_SEEDS = range(1, 201)      # no injected change: every alert is a false alert
INJECTED_SEEDS = range(1, 101)   # six injected changes per run
SENS_SEEDS = range(1, 101)       # one smaller change of varying size
SENS_FACTORS = [0.95, 0.9, 0.85, 0.8, 0.75]
# partner, market -> date the injected change starts (from the generator)
GOLDEN = {("ShopNest", "DE"): "2026-10-22", ("TravelCo", "DE"): "2026-10-21", ("StageTix", "UK"): "2026-10-24",
          ("ShopNest", "NL"): "2026-10-24", ("PayFlex", "UK"): "2026-10-23", ("RideNow", "ES"): "2026-10-20"}
OURS = "Ours (calibrated z + BH + change-point)"
METHODS = [OURS, *BASELINES]


def _no_floor_cfg() -> dict:
    cfg = copy.deepcopy(settings())
    cfg["detection"]["min_change_pct"] = dict.fromkeys(cfg["detection"]["min_change_pct"], 0)
    return cfg


def _alerts(sc: Scenario, seed: int, floor: bool = True) -> tuple[dict[str, set], object]:
    v = validate(generate(seed=seed, scenario=sc), end="2026-11-02")
    ours = detect(v.records, v.as_of_date, None if floor else _no_floor_cfg())
    out = {OURS: {(i["partner"], i["market"]) for i in ours.incidents}}
    out.update({k: f(v.records, v.as_of_date, floor) for k, f in BASELINES.items()})
    return out, ours


def h1(floor: bool = True) -> dict:
    res = {m: dict(noise_alerts=[], recall=0, extra=0, sensitivity={}) for m in METHODS}
    start_errors = []
    for s in NOISE_SEEDS:
        alerts, _ = _alerts(Scenario(inject_anomalies=False), s, floor)
        for m in METHODS:
            res[m]["noise_alerts"].append(len(alerts[m]))
    for s in INJECTED_SEEDS:
        alerts, ours = _alerts(Scenario(), s, floor)
        for m in METHODS:
            res[m]["recall"] += len(alerts[m] & set(GOLDEN))
            res[m]["extra"] += len(alerts[m] - set(GOLDEN))
        for i in ours.incidents:
            k = (i["partner"], i["market"])
            if k in GOLDEN and i["change_start_date"]:
                start_errors.append(abs((date.fromisoformat(i["change_start_date"]) - date.fromisoformat(GOLDEN[k])).days))
    for f in SENS_FACTORS:  # RideNow IT quote rate multiplied by f from 2026-10-23
        hits = dict.fromkeys(METHODS, 0)
        for s in SENS_SEEDS:
            alerts, _ = _alerts(Scenario(inject_anomalies=False, undocumented_change=True, undocumented_factor=f), s, floor)
            for m in METHODS:
                hits[m] += ("RideNow", "IT") in alerts[m]
        for m in METHODS:
            res[m]["sensitivity"][f] = hits[m]
    start_errors.sort()
    return dict(methods=res, start_errors=dict(n=len(start_errors), median=start_errors[len(start_errors) // 2],
                                                p90=start_errors[int(len(start_errors) * 0.9)], max=start_errors[-1]))


def _section(r: dict) -> list[str]:
    n_noise, n_inj, n_sens = len(NOISE_SEEDS), len(INJECTED_SEEDS), len(SENS_SEEDS)
    lines = [
        f"| Method | False alerts per run, noise only ({n_noise} runs) | Runs with any false alert | "
        f"Injected changes found ({n_inj} runs x 6) | Extra alerts on injected runs |",
        "|---|---|---|---|---|"]
    for m in METHODS:
        x = r["methods"][m]
        na = x["noise_alerts"]
        lines.append(f"| {m} | {sum(na) / len(na):.2f} | {sum(a > 0 for a in na)}/{len(na)} | "
                     f"{x['recall']}/{6 * n_inj} | {x['extra']} |")
    lines += ["", f"Smaller real change (RideNow IT quote rate multiplied by f from 2026-10-23): runs detected out of {n_sens}", "",
              "| Method | " + " | ".join(f"{(f - 1) * 100:+.0f}%" for f in SENS_FACTORS) + " |",
              "|---|" + "---|" * len(SENS_FACTORS)]
    for m in METHODS:
        lines.append(f"| {m} | " + " | ".join(str(r["methods"][m]["sensitivity"][f]) for f in SENS_FACTORS) + " |")
    e = r["start_errors"]
    lines += ["", f"Change-start date (ours only; the baselines do not estimate it): error over {e['n']} found incidents "
              f"median {e['median']} days, 90th percentile {e['p90']}, max {e['max']}."]
    return lines


def h1_markdown(with_floor: dict, without_floor: dict) -> str:
    lines = [
        "# Experiment H1: detection (measured)", "",
        "Synthetic data, end date 2026-11-02, 14-day current window vs 28-day baseline. Every method sees the same",
        "qualified segments (same freshness, coverage and volume gates) and the same 7 metrics.",
        "An alert = a partner x market segment flagged. Command: `python -m experiments.h1_detection`.", "",
        "## 1. With the minimum practical change (10% rates/premium, 15% volumes), as the agent runs", "",
        *_section(with_floor), "",
        "## 2. Without the minimum practical change (the statistical test alone)", "",
        *_section(without_floor), "",
        "Thresholds are each method's usual default; they were not tuned to a matched false-alert rate."]
    return "\n".join(lines) + "\n"


def main() -> None:
    r = dict(with_floor=h1(True), without_floor=h1(False))
    (OUT / "h1.json").write_text(json.dumps(r, indent=1))
    md = h1_markdown(r["with_floor"], r["without_floor"])
    (OUT / "h1.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
