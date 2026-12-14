"""Shared fixtures: the seed-42 dataset, its detection result and a known-good insight."""
import json

import pytest

from anomaly_agent.data.generate import generate
from anomaly_agent.data.validate import validate
from anomaly_agent.detection.detect import detect
from anomaly_agent.investigation.evidence import build_pack
from anomaly_agent.investigation.tools import Tools


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", default=False, help="run tests that call the Claude API")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--live"):
        return
    skip = pytest.mark.skip(reason="live test: run with --live (calls the Claude API)")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def world():
    v = validate(generate(), end="2026-11-02")
    r = detect(v.records, v.as_of_date)
    return v, r


@pytest.fixture(scope="session")
def travelco(world):
    """The TravelCo DE incident with its evidence pack and two real tool results."""
    v, r = world
    inc = next(i for i in r.incidents if i["partner"] == "TravelCo")
    pack = build_pack(v.records, inc, r.end)
    t = Tools(v.records, r.end)
    fc, _ = t.call("funnel_compare", dict(partner="TravelCo", market="DE", channel="all"))
    docs, _ = t.call("search_business_docs", dict(query="TravelCo DE price change tariff October"))
    ctx = dict(pack=pack, tool_results=[fc, docs],
               retrieved_docs=sorted({h["doc_name"] for h in json.loads(docs)["results"]}))
    return inc, ctx


@pytest.fixture()
def good_insight(travelco):
    inc, ctx = travelco
    fs = ctx["pack"]["funnel_split"]
    return {
        "incident_id": inc["incident_id"], "title": "TravelCo DE attachment rate down since 21 October",
        "summary": f"Attachment rate for TravelCo DE fell to {inc['current_value']}% from a {inc['baseline_value']}% baseline "
                   f"({inc['percentage_change']}%), starting {inc['change_start_date']}.",
        "metric": inc["metric"], "partner": inc["partner"], "market": inc["market"], "channel": inc["channel"],
        "current_value": inc["current_value"], "baseline_value": inc["baseline_value"],
        "percentage_change": inc["percentage_change"], "change_start_date": inc["change_start_date"],
        "driver_class": "pricing",
        "likely_reason": "The drop coincides with the DE tariff increase of about 18 percent, which is shown upfront on the offer banner.",
        "hypotheses": [
            {"statement": "The visible DE price increase reduced offer engagement.", "status": "supported",
             "evidence": f"Quote rate {fs['quote_rate']['current']}% vs {fs['quote_rate']['baseline']}%; EV-TRAVELCO-DE-TARIFF on 2026-10-21."},
            {"statement": "A checkout release changed the flow.", "status": "refuted",
             "evidence": "No TravelCo checkout releases in October or November 2026."},
        ],
        "evidence": [
            f"[Data] funnel_compare: quote rate {fs['quote_rate']['current']}% vs {fs['quote_rate']['baseline']}% baseline.",
            f"[Data] evidence pack: quote rate explains {fs['quote_rate_share_pct']}% of the change.",
            "[Context] Pricing and Product Change Log v4.2: DE tariff increase of about 18 percent on 2026-10-21.",
        ],
        "limitations": ["No holdout group was used for the price change."],
        "source_references": ["Pricing and Product Change Log v4.2"],
        "confidence": "High",
    }
