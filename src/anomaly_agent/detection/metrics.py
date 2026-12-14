"""Metric definitions shared by the detector, the evidence pack and the tools.

All window values are ratio-of-sums (never an average of daily ratios), so a rate for a
window equals total numerator / total denominator.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from anomaly_agent.data.generate import add_days

# rate metric -> (numerator, denominator)
RATES = {
    "attachment_rate": ("purchases", "offers"),
    "quote_rate": ("quotes", "offers"),
    "conversion_rate": ("purchases", "quotes"),
}
LEVELS = ["avg_premium", "offers", "purchases", "gws"]
METRICS = list(RATES) + LEVELS
# Order used to choose the headline metric of an incident (business importance).
HEADLINE_PRIORITY = ["attachment_rate", "conversion_rate", "quote_rate", "avg_premium", "offers", "gws", "purchases"]
UNITS = {"attachment_rate": "percent", "quote_rate": "percent", "conversion_rate": "percent",
         "avg_premium": "EUR", "offers": "offers per day", "purchases": "policies per day", "gws": "EUR per day"}


def windows(end: str, current_days: int = 14, baseline_days: int = 28) -> dict:
    cur_start = add_days(end, -(current_days - 1))
    return dict(
        current=(cur_start, end),
        previous=(add_days(cur_start, -current_days), add_days(cur_start, -1)),
        baseline=(add_days(cur_start, -baseline_days), add_days(cur_start, -1)),
    )


def in_window(r: dict, w: tuple[str, str]) -> bool:
    return w[0] <= r["sales_date"] <= w[1]


def totals(rows: list[dict]) -> dict:
    t = dict(offers=0.0, quotes=0.0, purchases=0.0, gws=0.0)
    days = set()
    for r in rows:
        for k in t:
            t[k] += r[k]
        days.add(r["sales_date"])
    t["days"] = len(days)
    return t


def value_of(t: dict, metric: str) -> float:
    """Window value of a metric from totals (rates in percent, volumes per day)."""
    if metric in RATES:
        n, d = RATES[metric]
        return 100 * t[n] / t[d] if t[d] else 0.0
    if metric == "avg_premium":
        return t["gws"] / t["purchases"] if t["purchases"] else 0.0
    return t[metric] / t["days"] if t["days"] else 0.0


def funnel(rows: list[dict]) -> dict:
    t = totals(rows)
    return {m: value_of(t, m) for m in METRICS} | {"days": t["days"], "total_offers": t["offers"],
                                                   "total_purchases": t["purchases"]}


def daily(rows: list[dict]) -> dict[str, dict]:
    """Totals per day, sorted by date."""
    by = defaultdict(list)
    for r in rows:
        by[r["sales_date"]].append(r)
    return {d: totals(by[d]) for d in sorted(by)}


def weekday(iso: str) -> int:
    return date.fromisoformat(iso).weekday()


def pct(cur: float, base: float) -> float:
    return (cur - base) / base * 100 if base else 0.0
