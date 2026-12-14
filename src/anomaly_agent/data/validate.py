"""Validate and normalise raw records.

Invalid records are quarantined with their problems. The run is blocked when too many
records are invalid, the data is stale, or there is not enough history.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import date

from anomaly_agent.data.generate import add_days, round2

REQUIRED = ["record_id", "sales_date", "partner", "market", "product", "channel",
            "offers", "quotes", "purchases", "gws", "avg_premium"]
NUMERIC = ["offers", "quotes", "purchases", "gws", "avg_premium"]
PARTNERS = {"travelco": "TravelCo", "shopnest": "ShopNest", "ridenow": "RideNow",
            "payflex": "PayFlex", "stagetix": "StageTix"}


@dataclass
class ValidationResult:
    valid: bool
    blocking_issues: list[str]
    records: list[dict]
    quarantine: list[dict]
    records_received: int
    invalid_ratio_pct: float
    date_from: str | None
    date_to: str | None
    distinct_days: int
    as_of_date: str
    data_age_days: int | None
    summary: dict = field(default_factory=dict)


def _blank(v) -> bool:
    return v is None or str(v).strip() == ""


def _to_num(v) -> float:
    if v is None or v == "":
        return math.nan
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^0-9.\-]", "", str(v))
    try:
        return float(s)
    except ValueError:
        return math.nan


def _valid_date(s: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    try:
        return date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False


def _num(x: float):
    """Keep whole numbers as int so JSON output stays clean (912, not 912.0)."""
    return int(x) if math.isfinite(x) and float(x).is_integer() else x


def validate(raw: list[dict], end: str, current_days: int = 14, baseline_days: int = 28,
             max_invalid_ratio: float = 0.05, max_age_days: int = 3) -> ValidationResult:
    valid: list[dict] = []
    issues: list[dict] = []
    seen: set[str] = set()
    for r in raw:
        problems = [f"missing {f}" for f in REQUIRED if _blank(r.get(f))]
        n = {}
        for f in NUMERIC:
            x = _to_num(r.get(f))
            if not _blank(r.get(f)) and not math.isfinite(x):
                problems.append(f"{f} is not numeric")
            if math.isfinite(x) and x < 0:
                problems.append(f"{f} is negative ({_num(x)})")
            n[f] = x
        sd = str(r.get("sales_date") or "").strip()
        if r.get("sales_date") and not _valid_date(sd):
            problems.append("invalid date")
        if math.isfinite(n["quotes"]) and math.isfinite(n["offers"]) and n["quotes"] > n["offers"]:
            problems.append("quotes exceed offers")
        if math.isfinite(n["purchases"]) and math.isfinite(n["quotes"]) and n["purchases"] > n["quotes"]:
            problems.append("purchases exceed quotes")
        pk = str(r.get("partner") or "").strip().lower()
        norm = dict(
            record_id=str(r.get("record_id") or "").strip(),
            sales_date=sd,
            partner=PARTNERS.get(pk, str(r.get("partner") or "").strip()),
            market=str(r.get("market") or "").strip().upper(),
            product=str(r.get("product") or "").strip(),
            channel=str(r.get("channel") or "").strip().lower(),
            offers=_num(n["offers"]), quotes=_num(n["quotes"]), purchases=_num(n["purchases"]),
            gws=round2(n["gws"]) if math.isfinite(n["gws"]) else n["gws"],
            # avg premium is recomputed from GWS / purchases: the input value is not trusted
            avg_premium=round2(n["gws"] / n["purchases"]) if (math.isfinite(n["purchases"]) and n["purchases"] > 0) else 0,
        )
        key = "|".join([norm["sales_date"], norm["partner"], norm["market"], norm["product"], norm["channel"]])
        if not problems and key in seen:
            problems.append("duplicate record for " + key)
        if problems:
            issues.append(dict(record_id=norm["record_id"] or "(none)", problems=problems,
                               raw_json=json.dumps(r, default=str)))
            continue
        seen.add(key)
        valid.append(norm)

    dates = sorted(v["sales_date"] for v in valid)
    distinct = len(set(dates))
    ratio = len(issues) / len(raw) if raw else 1.0
    needed = current_days + baseline_days
    as_of = add_days(end, 1)
    latest = dates[-1] if dates else None
    age = (date.fromisoformat(as_of) - date.fromisoformat(latest)).days if latest else None
    blocking = []
    if not raw:
        blocking.append("No records received")
    if ratio > max_invalid_ratio:
        blocking.append(f"Invalid record ratio {ratio * 100:.1f}% exceeds limit of {max_invalid_ratio * 100:g}%")
    if latest and age > max_age_days:
        blocking.append(f"Data is stale: newest record {latest} is {age} days old on {as_of} (limit {max_age_days} days)")
    if distinct < needed:
        blocking.append(f"Only {distinct} days of valid history; {needed} required for baseline + current window")
    return ValidationResult(
        valid=not blocking, blocking_issues=blocking, records=valid, quarantine=issues,
        records_received=len(raw), invalid_ratio_pct=round2(ratio * 100),
        date_from=dates[0] if dates else None, date_to=latest, distinct_days=distinct,
        as_of_date=as_of, data_age_days=age,
    )
