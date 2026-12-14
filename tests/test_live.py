"""Live tests: call Claude through the Messages API (opt-in: pytest -m live --live). They cost tokens."""
import pytest

from anomaly_agent.pipeline import run
from tests.test_pipeline import _assert_golden


@pytest.mark.live
def test_live_normal(tmp_path):
    report = run(scenario="normal", mode="live", out_dir=tmp_path, state_path=tmp_path / "s.db", fresh_state=True)
    _assert_golden(report)


@pytest.mark.live
def test_live_undocumented_change(tmp_path):
    report = run(scenario="undocumented_change", mode="live", out_dir=tmp_path, state_path=tmp_path / "s.db",
                 fresh_state=True)
    i = next(x for x in report["insights"] if x["incident"]["incident_id"] == "INC-20261102-RIDENOW-IT-APP-attachment_rate")
    ins = i["insight"]
    assert ins["likely_reason"] is None or ins["confidence"] == "Low"
    assert ins["driver_class"] == "unexplained"
