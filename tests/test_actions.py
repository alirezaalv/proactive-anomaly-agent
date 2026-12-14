"""Step 5 - actions: playbook tasks per driver, compliance flag and duplicate suppression."""
from pathlib import Path

import pytest
import yaml

from anomaly_agent.actions.dedup import Store
from anomaly_agent.actions.playbook import recommend

GOLD = yaml.safe_load((Path(__file__).parent / "golden" / "expected.yaml").read_text())


@pytest.mark.parametrize("g", GOLD["incidents"], ids=lambda g: g["id"])
def test_playbook_roles_and_compliance(world, g):
    _, r = world
    inc = next(i for i in r.incidents if i["incident_id"] == g["id"])
    rec = recommend({"driver_class": g["driver_class"]}, inc, r.as_of)
    assert [t["role"] for t in rec["tasks"]] == g["roles"]
    assert rec["type"] == ("improve" if g["direction"] == "up" else "fix")
    assert rec["compliance_review_required"] == g.get("compliance_review_required", False)
    for t in rec["tasks"]:
        assert t["success_metric"] and t["guardrail_metric"] and t["due_date"] > r.as_of
        assert "{" not in t["action"]


def test_compliance_never_scales_default_selection(world):
    _, r = world
    inc = next(i for i in r.incidents if i["partner"] == "RideNow")
    rec = recommend({"driver_class": "default_selection"}, inc, r.as_of)
    text = " ".join(t["action"] for t in rec["tasks"]).lower()
    assert "explicit" in text and "roll out" not in text.replace("before any rollout", "")
    assert "PS15/22" in rec["compliance_note"]


def test_dedup(tmp_path, world):
    _, r = world
    s = Store(tmp_path / "s.db")
    inc = r.incidents[0]
    assert not s.is_duplicate(inc)
    s.publish(inc, {"title": "x"}, "RUN-1", r.as_of)
    assert s.is_duplicate(inc)
    assert s.mark_seen(inc, r.as_of) == 2
    s.set_action_status(inc, "action_completed")
    assert not s.is_duplicate(inc)
