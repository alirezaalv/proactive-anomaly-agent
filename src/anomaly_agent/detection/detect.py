"""Deterministic anomaly detection (detector v2).

Per partner x market segment:
  1. qualification gates (freshness, window coverage, volume floor); unreliable segments are
     reported with a reason and not tested;
  2. one test per metric: overdispersed two-proportion z for rates, same-weekday log z for levels;
  3. Benjamini-Hochberg across every test in the run, then a minimum practical change;
  4. flagged metrics of one segment become one incident (headline metric by business priority);
  5. channel localisation; CUSUM confirms the shift is sustained and a change-point fit dates it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from anomaly_agent.config import settings
from anomaly_agent.data.generate import round2
from anomaly_agent.detection import stats
from anomaly_agent.detection.metrics import (
    HEADLINE_PRIORITY,
    METRICS,
    RATES,
    UNITS,
    daily,
    funnel,
    in_window,
    pct,
    totals,
    value_of,
    weekday,
    windows,
)


@dataclass
class DetectionResult:
    end: str
    as_of: str
    incidents: list[dict]
    rejected: list[dict]
    segments_checked: int
    tests_run: int
    tests: list[dict] = field(default_factory=list)


def _test(rows: list[dict], metric: str, w: dict) -> dict:
    cur = [r for r in rows if in_window(r, w["current"])]
    base = [r for r in rows if in_window(r, w["baseline"])]
    tc, tb = totals(cur), totals(base)
    dc, db = daily(cur), daily(base)
    if metric in RATES:
        n, d = RATES[metric]
        res = stats.rate_test(tc[n], tc[d], tb[n], tb[d], [(x[n], x[d]) for x in db.values()])
        res["current"] *= 100
        res["baseline"] *= 100
    else:
        def series(dd):
            return [value_of(x, metric) for x in dd.values()]
        res = stats.level_test(series(dc), series(db), [weekday(k) for k in dc], [weekday(k) for k in db],
                                    value_of(tc, metric), value_of(tb, metric))
    res["pct"] = pct(res["current"], res["baseline"])
    return res


def _std_residuals(rows: list[dict], metric: str, w: dict, test: dict) -> tuple[list[str], list[float]]:
    """Standardized daily residuals over baseline + current window (oldest first), for CUSUM."""
    span = (w["baseline"][0], w["current"][1])
    dd = daily([r for r in rows if in_window(r, span)])
    days = list(dd)
    if metric in RATES:
        n, d = RATES[metric]
        p0 = test["baseline"] / 100
        phi = test.get("phi", 1.0)
        out = []
        for k in days:
            x = dd[k]
            out.append((x[n] / x[d] - p0) / math.sqrt(phi * p0 * (1 - p0) / x[d]) if x[d] and 0 < p0 < 1 else 0.0)
        return days, out
    resid = test.get("std_residuals") or []
    return days, (resid if len(resid) == len(days) else [0.0] * len(days))


def qualification_gates(rows: list[dict], w: dict, as_of: str, cfg: dict) -> list[str]:
    from datetime import date
    det, cur_days, base_days = cfg["detection"], cfg["windows"]["current_days"], cfg["windows"]["baseline_days"]
    reasons = []
    last = max(r["sales_date"] for r in rows)
    age = (date.fromisoformat(as_of) - date.fromisoformat(last)).days
    if age > cfg["data"]["max_data_age_days"]:
        reasons.append(f"Stale data: last record {last} is {age} days old (limit {cfg['data']['max_data_age_days']})")
    cur = [r for r in rows if in_window(r, w["current"])]
    base = [r for r in rows if in_window(r, w["baseline"])]
    cd, bd = len({r["sales_date"] for r in cur}), len({r["sales_date"] for r in base})
    if cd < cur_days * det["min_window_coverage"]:
        reasons.append(f"Incomplete current window: {cd} of {cur_days} days present")
    if bd < base_days * det["min_window_coverage"]:
        reasons.append(f"Insufficient baseline history: {bd} of {base_days} days present")
    tb, tc = totals(base), totals(cur)
    expected = (tb["purchases"] / tb["offers"] * tc["offers"]) if tb["offers"] else 0.0
    if expected < det["min_expected_events"]:
        reasons.append(f"Insufficient volume: {expected:.0f} purchases expected in the current window "
                       f"(minimum {det['min_expected_events']})")
    return reasons


def detect(records: list[dict], as_of: str, cfg: dict | None = None) -> DetectionResult:
    cfg = cfg or settings()
    det = cfg["detection"]
    end = max(r["sales_date"] for r in records)
    w = windows(end, cfg["windows"]["current_days"], cfg["windows"]["baseline_days"])

    segments: dict[tuple[str, str], list[dict]] = {}
    for r in records:
        segments.setdefault((r["partner"], r["market"]), []).append(r)

    rejected, tests = [], []
    for (partner, market), rows in sorted(segments.items()):
        reasons = qualification_gates(rows, w, as_of, cfg)
        if reasons:
            rejected.append(dict(partner=partner, market=market, rejection_reasons=reasons))
            continue
        for m in METRICS:
            t = _test(rows, m, w)
            tests.append(dict(partner=partner, market=market, metric=m, **t))

    keep = stats.benjamini_hochberg([t["p"] for t in tests], det["fdr_q"])
    flagged = [t for t, k in zip(tests, keep, strict=True) if k and abs(t["pct"]) >= det["min_change_pct"][t["metric"]]]
    for t, k in zip(tests, keep, strict=True):
        t["fdr_significant"] = k

    incidents = []
    by_seg: dict[tuple[str, str], list[dict]] = {}
    for t in flagged:
        by_seg.setdefault((t["partner"], t["market"]), []).append(t)
    for (partner, market), ts in by_seg.items():
        ts.sort(key=lambda t: HEADLINE_PRIORITY.index(t["metric"]))
        head = ts[0]
        rows = segments[(partner, market)]
        incidents.append(_build_incident(partner, market, head, ts[1:], rows, w, end, cfg))
    incidents.sort(key=lambda i: -abs(i["z_score"]))
    return DetectionResult(end=end, as_of=as_of, incidents=incidents, rejected=rejected,
                           segments_checked=len(segments), tests_run=len(tests), tests=tests)


def _build_incident(partner, market, head, related, rows, w, end, cfg) -> dict:
    det = cfg["detection"]
    metric = head["metric"]
    channels = sorted({r["channel"] for r in rows})
    channel, test, localisation = "all", head, f"Segment-wide change ({', '.join(channels)})"
    if len(channels) == 1:
        channel, localisation = channels[0], f"Single-channel segment ({channels[0]})"
    else:
        per = {c: _test([r for r in rows if r["channel"] == c], metric, w) for c in channels}
        movers = [c for c, t in per.items() if t["p"] < 0.05 and abs(t["pct"]) >= det["min_change_pct"][metric]
                  and math.copysign(1, t["pct"]) == math.copysign(1, head["pct"])]
        quiet = [c for c, t in per.items() if abs(t["pct"]) < det["min_change_pct"][metric] / 2]
        if len(movers) == 1 and len(quiet) == len(channels) - 1:
            channel, test = movers[0], per[movers[0]]
            others = "; ".join(f"{c} {per[c]['pct']:+.1f}%" for c in quiet)
            localisation = f"Localised to {channel} channel ({others})"
    seg_rows = rows if channel == "all" else [r for r in rows if r["channel"] == channel]
    days, resid = _std_residuals(seg_rows, metric, w, test)
    direction = 1 if test["pct"] > 0 else -1
    _, sustained = stats.cusum_start(resid, direction, det["cusum_k"], det["cusum_h"])
    start_idx = stats.change_point(resid)
    if channel != "all" and len(channels) > 1:
        # report related changes on the same scope as the headline (the localised channel)
        related = [dict(_test(seg_rows, t["metric"], w), metric=t["metric"]) for t in related]
    cur_f = funnel([r for r in seg_rows if in_window(r, w["current"])])
    products = ", ".join(sorted({r["product"] for r in seg_rows}))
    iid = f"INC-{end.replace('-', '')}-{partner.upper()}-{market}-{channel.upper()}-{metric}"
    return dict(
        incident_id=iid, partner=partner, market=market, channel=channel, product=products,
        metric=metric, unit=UNITS[metric],
        current_value=round2(test["current"]), baseline_value=round2(test["baseline"]),
        absolute_change=round2(test["current"] - test["baseline"]), percentage_change=round2(test["pct"]),
        z_score=round2(test["z"]), p_value=float(f"{test['p']:.3g}"),
        change_start_date=days[start_idx] if start_idx is not None else None, sustained=sustained,
        localisation=localisation, direction="up" if direction > 0 else "down",
        current_window=f"{w['current'][0]}..{w['current'][1]}", baseline_window=f"{w['baseline'][0]}..{w['baseline'][1]}",
        total_offers=round(cur_f["total_offers"]), total_purchases=round(cur_f["total_purchases"]),
        related_changes=[dict(metric=t["metric"], scope=channel, current_value=round2(t["current"]), baseline_value=round2(t["baseline"]),
                              percentage_change=round2(t["pct"]), z_score=round2(t["z"])) for t in related],
        detection_method="overdispersed two-proportion z (rates) / same-weekday log z (levels), BH-FDR, min change, CUSUM + change-point start",
    )
