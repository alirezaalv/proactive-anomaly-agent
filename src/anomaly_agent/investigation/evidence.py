"""Deterministic evidence pack, built before Claude sees an incident.

Production root-cause systems narrow the candidates in code first and let the model rank and
explain (README > Evidence). The pack holds:
  - funnel_split: how much of an attachment-rate change comes from quote rate vs conversion
    (exact log split, ln A = ln Q + ln C, with LMDI points);
  - breakdown: the incident metric by channel and by product, with each group's share of the change
    (Kitagawa mix-vs-rate for rates);
  - peers: the same metric for the partner's other markets and other partners in the market;
  - matched_events: change-log events with the same scope that started near the change start date.
"""
from __future__ import annotations

import math
from datetime import date

from anomaly_agent.data.generate import add_days, round2
from anomaly_agent.detection.metrics import RATES, funnel, in_window, pct, totals, value_of, windows
from anomaly_agent.investigation import knowledge as kb


def _r(x):
    return round2(x) if isinstance(x, float) else x


def funnel_split(cur: dict, base: dict) -> dict | None:
    a1, a0 = cur["attachment_rate"], base["attachment_rate"]
    q1, q0 = cur["quote_rate"], base["quote_rate"]
    c1, c0 = cur["conversion_rate"], base["conversion_rate"]
    if min(a1, a0, q1, q0, c1, c0) <= 0 or a1 == a0:
        return None
    la, lq, lc = math.log(a1 / a0), math.log(q1 / q0), math.log(c1 / c0)
    weight = (a1 - a0) / la  # LMDI weight turns log terms into percentage points
    return dict(
        attachment_rate_change_points=_r(a1 - a0),
        quote_rate_share_pct=_r(100 * lq / la), conversion_rate_share_pct=_r(100 * lc / la),
        quote_rate_points=_r(weight * lq), conversion_rate_points=_r(weight * lc),
        quote_rate=dict(current=_r(q1), baseline=_r(q0), pct_change=_r(pct(q1, q0))),
        conversion_rate=dict(current=_r(c1), baseline=_r(c0), pct_change=_r(pct(c1, c0))),
    )


def breakdown(rows: list[dict], metric: str, by: str, w: dict) -> list[dict]:
    """Metric per group, current vs baseline, and each group's share of the overall change."""
    groups = sorted({r[by] for r in rows})
    cur_all = [r for r in rows if in_window(r, w["current"])]
    base_all = [r for r in rows if in_window(r, w["baseline"])]
    tc, tb = totals(cur_all), totals(base_all)
    out = []
    if metric in RATES:
        n, d = RATES[metric]
        total_change = value_of(tc, metric) - value_of(tb, metric)
        for g in groups:
            gc = totals([r for r in cur_all if r[by] == g])
            gb = totals([r for r in base_all if r[by] == g])
            r1, r0 = value_of(gc, metric), value_of(gb, metric)
            w1 = gc[d] / tc[d] if tc[d] else 0.0
            w0 = gb[d] / tb[d] if tb[d] else 0.0
            rate_eff = (w1 + w0) / 2 * (r1 - r0)
            mix_eff = (r1 + r0) / 2 * (w1 - w0)
            out.append(dict(group=g, current=_r(r1), baseline=_r(r0), pct_change=_r(pct(r1, r0)),
                            share_of_volume_pct=_r(100 * w1), rate_effect_points=_r(rate_eff),
                            mix_effect_points=_r(mix_eff),
                            share_of_change_pct=_r(100 * (rate_eff + mix_eff) / total_change) if total_change else None))
    else:
        total_change = value_of(tc, metric) - value_of(tb, metric)
        for g in groups:
            gc = totals([r for r in cur_all if r[by] == g])
            gb = totals([r for r in base_all if r[by] == g])
            v1, v0 = value_of(gc, metric), value_of(gb, metric)
            if metric == "avg_premium":
                share = None  # a ratio of sums: per-group shares are not additive
            else:
                share = _r(100 * (v1 - v0) / total_change) if total_change else None
            out.append(dict(group=g, current=_r(v1), baseline=_r(v0), pct_change=_r(pct(v1, v0)),
                            share_of_change_pct=share))
    return out


def peers(records: list[dict], inc: dict, w: dict, unreliable: set = frozenset()) -> dict:
    m = inc["metric"]

    def val(rows):
        c = funnel([r for r in rows if in_window(r, w["current"])])[m]
        b = funnel([r for r in rows if in_window(r, w["baseline"])])[m]
        return dict(current=_r(c), baseline=_r(b), pct_change=_r(pct(c, b)))

    same_partner = {}
    for mk in sorted({r["market"] for r in records if r["partner"] == inc["partner"]} - {inc["market"]}):
        if (inc["partner"], mk) in unreliable:
            continue
        rows = [r for r in records if r["partner"] == inc["partner"] and r["market"] == mk]
        if any(in_window(r, w["baseline"]) for r in rows) and any(in_window(r, w["current"]) for r in rows):
            same_partner[mk] = val(rows)
    same_market = {}
    for p in sorted({r["partner"] for r in records if r["market"] == inc["market"]} - {inc["partner"]}):
        if (p, inc["market"]) in unreliable:
            continue
        rows = [r for r in records if r["partner"] == p and r["market"] == inc["market"]]
        if any(in_window(r, w["baseline"]) for r in rows) and any(in_window(r, w["current"]) for r in rows):
            same_market[p] = val(rows)
    return {"same_partner_other_markets": same_partner, "same_market_other_partners": same_market,
            "excluded_unreliable_segments": sorted(f"{p} {m}" for p, m in unreliable)}


def match_events(inc: dict, before_days: int = 7, after_days: int = 2) -> list[dict]:
    start = inc.get("change_start_date")
    if not start:
        return []
    lo, hi = add_days(start, -before_days), add_days(start, after_days)
    out = []
    for e in kb.events():
        if e["partner"] != inc["partner"] or e["market"] != inc["market"]:
            continue
        if inc["channel"] != "all" and e["channel"] not in ("all", inc["channel"]):
            continue
        if lo <= e["date"] <= hi:
            gap = (date.fromisoformat(start) - date.fromisoformat(e["date"])).days
            out.append(dict(e, days_before_change_start=gap))
    return sorted(out, key=lambda e: abs(e["days_before_change_start"]))


def _since_start(rows: list[dict], inc: dict, end: str) -> dict | None:
    """The metric from change_start_date to the end. The 14-day current window can include days
    before the change, which dilutes the headline value."""
    start = inc.get("change_start_date")
    if not start:
        return None
    after = [r for r in rows if start <= r["sales_date"] <= end]
    days = len({r["sales_date"] for r in after})
    return dict(window=f"{start}..{end}", days=days, value=_r(funnel(after)[inc["metric"]]) if after else None,
                baseline_value=inc["baseline_value"])


def build_pack(records: list[dict], inc: dict, end: str, unreliable: set = frozenset()) -> dict:
    """unreliable: (partner, market) segments rejected by the reliability gates; never used as peers."""
    w = windows(end)
    seg = [r for r in records if r["partner"] == inc["partner"] and r["market"] == inc["market"]]
    seg_ch = seg if inc["channel"] == "all" else [r for r in seg if r["channel"] == inc["channel"]]
    cur = funnel([r for r in seg_ch if in_window(r, w["current"])])
    base = funnel([r for r in seg_ch if in_window(r, w["baseline"])])
    return dict(
        incident_id=inc["incident_id"],
        windows=dict(current=f"{w['current'][0]}..{w['current'][1]}", baseline=f"{w['baseline'][0]}..{w['baseline'][1]}"),
        funnel_current={k: _r(v) for k, v in cur.items()},
        funnel_baseline={k: _r(v) for k, v in base.items()},
        # the attachment split is only meaningful when the incident is about a funnel rate
        funnel_split=funnel_split(cur, base) if inc["metric"] in RATES else None,
        breakdown_by_channel=breakdown(seg, inc["metric"], "channel", w),
        breakdown_by_product=breakdown(seg_ch, inc["metric"], "product", w),
        peers=peers(records, inc, w, unreliable),
        since_change_start=_since_start(seg_ch, inc, end),
        matched_events=match_events(inc),
        event_window="events of the same partner, market and channel starting 7 days before to 2 days after change_start_date",
    )
