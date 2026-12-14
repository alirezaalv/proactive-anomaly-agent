"""Deterministic checks on a Claude insight. Each check is a plain function returning (passed, detail).

Every number must be grounded in a tool result or the evidence pack, cited sources must have been
retrieved, and the driver must match the change log.
"""
from __future__ import annotations

import json
import re

from pydantic import ValidationError

from anomaly_agent.investigation.schema import DRIVER_CLASSES, Insight

OVERCLAIM = re.compile(r"\b(proves?|proven|definitely|certainly|undoubtedly|is caused by|was caused by|caused the|clearly due to)\b", re.I)
NUM = re.compile(r"(?<![\w.])[-+−]?\d+(?:[.,]\d+)?")
_M = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
MONTH_DATE = rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+{_M}(?:\s+\d{{4}})?|\b{_M}\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?"
ALLOWED_CONSTANTS = {7.0, 8.0, 14.0, 28.0, 42.0, 0.0, 1.0, 2.0, 3.0, 4.0, 100.0}


def _near(a: float, b: float, rel: float = 0.005, abs_: float = 0.051) -> bool:
    return abs(a - b) <= max(abs(b) * rel, abs_)


def _numbers_in(text: str) -> list[float]:
    # drop ISO dates and date ranges first so their parts are not read as metric values
    text = re.sub(r"\d{4}-\d{2}-\d{2}", " ", text)
    # "20 and 21 Oct", "12 to 25 October": the first day of a pair of dates
    text = re.sub(rf"\b\d{{1,2}}(?=\s+(?:and|to|-|–)\s+\d{{1,2}}\s+{_M})", " ", text, flags=re.I)
    text = re.sub(MONTH_DATE, " ", text, flags=re.I)
    text = re.sub(r"\.\.\s*\d{1,2}-\d{1,2}\b", " ", text)  # the end of a date range such as 2026-10-13..10-19
    # short dates: "10-21", "10-12 to 10-25" (month-day, not followed by % or a decimal)
    text = re.sub(r"(?<![\d.\-])(?:0?[1-9]|1[0-2])-(?:0?[1-9]|[12]\d|3[01])(?!\d|\.\d|%)", " ", text)
    out = []
    for m in NUM.findall(text):
        try:
            out.append(abs(float(m.replace("−", "-").replace(",", "."))))
        except ValueError:
            pass
    return out


def _source_numbers(*blobs) -> list[float]:
    nums = []
    for b in blobs:
        nums += _numbers_in(b if isinstance(b, str) else json.dumps(b))
    return nums


def check_values_match_detector(ins: dict, inc: dict, _ctx: dict):
    bad = [k for k in ("current_value", "baseline_value", "percentage_change")
           if not isinstance(ins.get(k), (int, float)) or not _near(ins[k], inc[k], 0.005, 0.02)]
    ids = [k for k in ("incident_id", "partner", "market", "metric", "channel") if str(ins.get(k, "")).lower() != str(inc[k]).lower()]
    ok = not bad and not ids
    return ok, "ok" if ok else f"mismatch: {', '.join(bad + ids)}"


def check_schema(ins: dict, _inc: dict, _ctx: dict):
    try:
        Insight.model_validate(ins)
        return True, "ok"
    except ValidationError as e:
        return False, f"{e.error_count()} schema errors: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:3])


def check_numbers_grounded(ins: dict, inc: dict, ctx: dict):
    sources = _source_numbers(inc, ctx.get("pack", {}), *ctx.get("tool_results", []))
    text_fields = [ins.get("title", ""), ins.get("summary", ""), ins.get("likely_reason") or ""] + \
        list(ins.get("evidence", [])) + [h.get("statement", "") + " " + h.get("evidence", "") for h in ins.get("hypotheses", [])]
    ungrounded = []
    for x in _numbers_in(" ".join(text_fields)):
        if x in ALLOWED_CONSTANTS:
            continue
        if any(_near(x, s) or (float(x).is_integer() and round(s) == x) or round(s, 1) == x for s in sources):
            continue
        ungrounded.append(x)
    ok = not ungrounded
    return ok, "ok" if ok else f"numbers not found in incident, evidence pack or tool results: {sorted(set(ungrounded))[:8]}"


def check_evidence_labels(ins: dict, _inc: dict, _ctx: dict):
    ev = ins.get("evidence", [])
    data = [e for e in ev if re.match(r"^\s*\[data\]", e, re.I) and re.search(r"\d", e)]
    context = [e for e in ev if re.match(r"^\s*\[context\]", e, re.I)]
    ok = len(data) >= 2 and len(context) >= 1
    return ok, "ok" if ok else f"{len(data)} [Data] items with numbers (need 2), {len(context)} [Context] items (need 1)"


def check_sources_retrieved(ins: dict, _inc: dict, ctx: dict):
    retrieved = set(ctx.get("retrieved_docs", []))
    allowed = retrieved | {e["id"] for e in ctx.get("pack", {}).get("matched_events", [])} | \
        {e["doc"] for e in ctx.get("pack", {}).get("matched_events", [])}
    refs = ins.get("source_references", [])
    unknown = [r for r in refs if not any(a.lower() in r.lower() for a in allowed)]
    ok = bool(refs) and not unknown
    return ok, "ok" if ok else (f"not retrieved: {unknown}" if unknown else "no source references")


def check_hypotheses(ins: dict, _inc: dict, ctx: dict):
    hyps = ins.get("hypotheses", [])
    if not hyps or any(h.get("status") not in ("supported", "refuted", "inconclusive") for h in hyps):
        return False, "every hypothesis needs status supported, refuted or inconclusive"
    if ins.get("confidence") == "High":
        if not any(h["status"] == "supported" for h in hyps):
            return False, "High confidence without a supported hypothesis"
        if not ctx.get("pack", {}).get("matched_events"):
            return False, "High confidence without a matched change event"
    return True, "ok"


NEGATED = re.compile(r"\b(not|never|no|cannot|can't|isn't|wasn't|un)\W*(\w+\W+){0,2}$", re.I)


def check_no_overclaim(ins: dict, _inc: dict, _ctx: dict):
    # Claims are the title, summary, likely reason and SUPPORTED hypotheses. Refuted or inconclusive
    # hypotheses are candidate explanations, and "this is not proven" is a hedge, not a claim.
    text = " ".join([ins.get("title", ""), ins.get("summary", ""), ins.get("likely_reason") or ""] +
                    [h.get("statement", "") for h in ins.get("hypotheses", []) if h.get("status") == "supported"])
    for m in OVERCLAIM.finditer(text):
        if not NEGATED.search(text[max(0, m.start() - 25):m.start()]):
            return False, f"causal overclaim: '{m.group(0)}'"
    return True, "ok"


def check_driver_consistent(ins: dict, _inc: dict, ctx: dict):
    d = ins.get("driver_class")
    if d not in DRIVER_CLASSES:
        return False, f"unknown driver_class {d}"
    events = ctx.get("pack", {}).get("matched_events", [])
    if not events:
        if d != "unexplained" and ins.get("confidence") != "Low":
            return False, "no matched event: use driver_class 'unexplained' or confidence Low"
        return True, "ok"
    types = {e["type"] for e in events}
    if d == "unexplained" or d in types:
        return True, "ok"
    return False, f"driver_class {d} does not match matched event types {sorted(types)}"


CHECKS = [
    ("values_match_detector", check_values_match_detector),
    ("schema_valid", check_schema),
    ("numbers_grounded", check_numbers_grounded),
    ("evidence_labels", check_evidence_labels),
    ("sources_retrieved", check_sources_retrieved),
    ("hypotheses_have_status", check_hypotheses),
    ("no_overclaim", check_no_overclaim),
    ("driver_consistent_with_change_log", check_driver_consistent),
]


def run_checks(insight: dict | None, incident: dict, ctx: dict) -> dict:
    if not insight:
        return dict(passed=False, results=[dict(name="investigation_completed", passed=False, detail="no insight")],
                    failed=["investigation_completed"])
    results = []
    for name, fn in CHECKS:
        try:
            ok, detail = fn(insight, incident, ctx)
        except Exception as e:  # a malformed insight must fail the check, never crash the run
            ok, detail = False, f"check error: {e}"
        results.append(dict(name=name, passed=ok, detail=detail))
    failed = [r["name"] for r in results if not r["passed"]]
    return dict(passed=not failed, results=results, failed=failed)
