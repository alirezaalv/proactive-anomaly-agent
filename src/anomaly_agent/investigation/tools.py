"""The 4 read-only tools Claude can call while investigating one incident.

Design (Anthropic, "Writing effective tools for agents"): few tools that do not overlap, strict
schemas with enums so wrong values cannot be sent, short readable results, and errors that say
how to fix the call. Every successful result contains "ok": true.
"""
from __future__ import annotations

import json

from anomaly_agent.data.generate import add_days
from anomaly_agent.detection import stats
from anomaly_agent.detection.metrics import METRICS, daily, funnel, in_window, pct, value_of, windows
from anomaly_agent.investigation import knowledge as kb
from anomaly_agent.investigation.evidence import _r
from anomaly_agent.investigation.evidence import breakdown as _breakdown

PARTNER_MARKETS = {"TravelCo": ["DE", "FR"], "ShopNest": ["DE", "NL", "BE"], "RideNow": ["ES", "IT", "PT"],
                   "PayFlex": ["UK"], "StageTix": ["UK"]}
PARTNERS = list(PARTNER_MARKETS)
MARKETS = sorted({m for ms in PARTNER_MARKETS.values() for m in ms})
CHANNELS = ["all", "web", "app"]


def _strict(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOL_DEFS = [
    {
        "name": "metric_trend",
        "description": (
            "Daily and weekly values of ONE metric for a partner and market (optionally one channel): the last 14 daily "
            "values, 8 weekly values, the current (last 14 days) and baseline (28 days before) window values, and the "
            "most likely date the change started. Use it to confirm a change and its timing."),
        "input_schema": _strict({
            "partner": {"type": "string", "enum": PARTNERS},
            "market": {"type": "string", "enum": MARKETS},
            "metric": {"type": "string", "enum": METRICS},
            "channel": {"type": "string", "enum": CHANNELS, "description": "web, app, or all (default)"},
        }, ["partner", "market", "metric", "channel"]),
        "strict": True,
    },
    {
        "name": "funnel_compare",
        "description": (
            "The full funnel for a partner and market (optionally one channel): offers per day, quote rate, conversion "
            "rate, attachment rate, average premium, purchases per day and GWS per day, for the current, previous and "
            "baseline windows with % changes. Use it to see which funnel stage moved."),
        "input_schema": _strict({
            "partner": {"type": "string", "enum": PARTNERS},
            "market": {"type": "string", "enum": MARKETS},
            "channel": {"type": "string", "enum": CHANNELS},
        }, ["partner", "market", "channel"]),
        "strict": True,
    },
    {
        "name": "breakdown",
        "description": (
            "One metric split by partner, market, channel or product, current vs baseline, with each group's share of "
            "the change. Filter with partner and/or market ('any' = no filter). Use it to localise a change or to "
            "check that peers did not move."),
        "input_schema": _strict({
            "metric": {"type": "string", "enum": METRICS},
            "by": {"type": "string", "enum": ["partner", "market", "channel", "product"]},
            "partner": {"type": "string", "enum": ["any"] + PARTNERS},
            "market": {"type": "string", "enum": ["any"] + MARKETS},
        }, ["metric", "by", "partner", "market"]),
        "strict": True,
    },
    {
        "name": "search_business_docs",
        "description": (
            "Search the business documents (partner configurations and releases, pricing and product change log, "
            "market differences, pilots and data feeds, metric definitions, sales process, investigation playbook). "
            "Returns up to 5 passages with doc_name and version. Documents give context only, never metric values."),
        "input_schema": _strict({"query": {"type": "string", "description": "keywords, e.g. 'ShopNest NL app release October'"}},
                                ["query"]),
        "strict": True,
    },
]


class ToolError(Exception):
    pass


class Tools:
    """Tool handlers bound to one run's validated records."""

    def __init__(self, records: list[dict], end: str, unreliable: set = frozenset()):
        self.records = records
        self.unreliable = set(unreliable)  # (partner, market) rejected by the reliability gates
        self.end = end
        self.w = windows(end)

    def _rows(self, partner, market, channel="all"):
        if partner in PARTNER_MARKETS and market not in ("any", None) and market not in PARTNER_MARKETS[partner]:
            raise ToolError(f"{partner} has no market {market}. Valid markets for {partner}: {', '.join(PARTNER_MARKETS[partner])}.")
        rows = [r for r in self.records if (partner in ("any", None) or r["partner"] == partner)
                and (market in ("any", None) or r["market"] == market)
                and (channel in ("all", None) or r["channel"] == channel)]
        if not rows:
            raise ToolError(f"No data for partner={partner}, market={market}, channel={channel}. "
                            "Try channel 'all' or check the partner's markets and channels.")
        return rows

    def metric_trend(self, partner, market, metric, channel="all"):
        rows = self._rows(partner, market, channel)
        dd = daily(rows)
        days = list(dd)
        last14 = [dict(date=d, value=_r(value_of(dd[d], metric))) for d in days[-14:]]
        weekly = []
        for k in range(8, 0, -1):
            hi = add_days(self.end, -(k - 1) * 7)
            lo = add_days(hi, -6)
            wk = [r for r in rows if lo <= r["sales_date"] <= hi]
            if wk:
                weekly.append(dict(week=f"{lo}..{hi}", value=_r(funnel(wk)[metric])))
        cur = funnel([r for r in rows if in_window(r, self.w["current"])])[metric]
        base = funnel([r for r in rows if in_window(r, self.w["baseline"])])[metric]
        span = [d for d in days if self.w["baseline"][0] <= d <= self.end]
        series = [value_of(dd[d], metric) for d in span]
        mean = sum(series) / len(series) if series else 0
        sd = (sum((x - mean) ** 2 for x in series) / max(1, len(series) - 1)) ** 0.5 if series else 0
        idx = stats.change_point([(x - mean) / sd for x in series]) if sd else None
        return dict(ok=True, partner=partner, market=market, channel=channel, metric=metric,
                    current_value=_r(cur), baseline_value=_r(base), pct_change=_r(pct(cur, base)),
                    estimated_change_start=span[idx] if idx is not None else None,
                    weekly=weekly, last_14_days=last14)

    def funnel_compare(self, partner, market, channel="all"):
        rows = self._rows(partner, market, channel)
        f = {k: funnel([r for r in rows if in_window(r, self.w[k])]) for k in ("current", "previous", "baseline")}
        out = {}
        for m in METRICS:
            c, p, b = f["current"][m], f["previous"][m], f["baseline"][m]
            out[m] = dict(current=_r(c), previous=_r(p), baseline=_r(b), pct_vs_baseline=_r(pct(c, b)),
                          pct_vs_previous=_r(pct(c, p)))
        return dict(ok=True, partner=partner, market=market, channel=channel,
                    windows={k: f"{v[0]}..{v[1]}" for k, v in self.w.items()}, metrics=out)

    def breakdown(self, metric, by, partner="any", market="any"):
        rows = self._rows(partner, market)
        groups = _breakdown(rows, metric, by, self.w)
        if by in ("partner", "market"):
            for g in groups:
                key = (g["group"], market) if by == "partner" else (partner, g["group"])
                if key in self.unreliable:
                    g["warning"] = "segment rejected by reliability gates (stale or incomplete data): do not use as evidence"
        return dict(ok=True, metric=metric, by=by, partner=partner, market=market, groups=groups)

    def search_business_docs(self, query):
        hits = kb.search(query)
        if not hits:
            raise ToolError("No passages matched. Use partner names, market codes and words like release, price, tier.")
        return dict(ok=True, query=query, results=hits)

    def call(self, name: str, args: dict) -> tuple[str, bool]:
        """Run a tool. Returns (JSON text, is_error)."""
        try:
            fn = getattr(self, name, None)
            if name not in {t["name"] for t in TOOL_DEFS} or fn is None:
                raise ToolError(f"Unknown tool {name}. Available: {', '.join(t['name'] for t in TOOL_DEFS)}.")
            return json.dumps(fn(**args), ensure_ascii=False), False
        except ToolError as e:
            return json.dumps({"ok": False, "error": str(e)}), True
        except TypeError as e:
            return json.dumps({"ok": False, "error": f"Bad arguments for {name}: {e}"}), True
