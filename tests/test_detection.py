"""Step 2 - detection: golden incidents, rejected segments and no false alerts on noise."""
from pathlib import Path

import pytest
import yaml

from anomaly_agent.data.generate import SCENARIOS, Scenario, generate
from anomaly_agent.data.validate import validate
from anomaly_agent.detection.detect import detect

GOLD = yaml.safe_load((Path(__file__).parent / "golden" / "expected.yaml").read_text())


def run(sc: Scenario, seed: int = 42):
    v = validate(generate(seed=seed, scenario=sc), end=GOLD["end_date"])
    return v, (detect(v.records, v.as_of_date) if v.valid else None)


@pytest.fixture(scope="module")
def normal():
    return run(SCENARIOS["normal"])


def test_exactly_the_six_golden_incidents(normal):
    _, r = normal
    assert sorted(i["incident_id"] for i in r.incidents) == sorted(g["id"] for g in GOLD["incidents"])


@pytest.mark.parametrize("g", GOLD["incidents"], ids=lambda g: g["id"])
def test_golden_values(normal, g):
    _, r = normal
    inc = next(i for i in r.incidents if i["incident_id"] == g["id"])
    for k in ["partner", "market", "channel", "metric", "current_value", "baseline_value", "percentage_change",
              "change_start_date", "direction"]:
        assert inc[k] == g[k], k
    assert inc["sustained"] is True
    assert inc["p_value"] < 1e-6


def test_pilots_rejected_with_reasons(normal):
    _, r = normal
    for g in GOLD["rejected"]:
        rej = next(x for x in r.rejected if (x["partner"], x["market"]) == (g["partner"], g["market"]))
        assert any(g["reason_contains"] in s for s in rej["rejection_reasons"])


@pytest.mark.parametrize("seed", range(1, 21))
def test_no_false_alerts_on_noise(seed):
    _, r = run(Scenario(inject_anomalies=False), seed=seed)
    assert r.incidents == []


def test_undocumented_change_is_detected():
    _, r = run(SCENARIOS["undocumented_change"])
    assert [i["incident_id"] for i in r.incidents] == [GOLD["scenarios"]["undocumented_change"]["incident"]]


def test_related_changes_use_the_incident_channel():
    import json

    from anomaly_agent.investigation.tools import Tools
    v = validate(generate(), end="2026-11-02")
    r = detect(v.records, v.as_of_date)
    inc = next(i for i in r.incidents if i["partner"] == "PayFlex")
    f = json.loads(Tools(v.records, r.end).call("funnel_compare", dict(partner="PayFlex", market="UK", channel="app"))[0])["metrics"]
    for c in inc["related_changes"]:
        assert c["scope"] == "app" and c["current_value"] == f[c["metric"]]["current"]


def test_t_p_value_matches_tables():
    from anomaly_agent.detection.stats import t_sf2
    assert abs(t_sf2(2.080, 21) - 0.05) < 1e-3   # two-sided 5% critical value, 21 dof
    assert abs(t_sf2(3.169, 10) - 0.01) < 1e-3
    assert t_sf2(0.0, 21) == 1.0

