"""Step 4 - quality: a correct insight passes; each kind of bad insight fails the right check."""
import copy

from anomaly_agent.quality.checks import run_checks


def failed(ins, travelco):
    inc, ctx = travelco
    return run_checks(ins, inc, ctx)["failed"]


def test_good_insight_passes(good_insight, travelco):
    assert failed(good_insight, travelco) == []


def test_wrong_number_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["current_value"] = round(ins["current_value"] * 1.1, 2)  # the wrong_numbers scenario
    assert "values_match_detector" in failed(ins, travelco)


def test_invented_number_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["evidence"][0] = "[Data] funnel_compare: quote rate fell 47.3% in two weeks."
    assert failed(ins, travelco) == ["numbers_grounded"]


def test_overclaim_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["likely_reason"] = "The drop was caused by the tariff increase, which proves price sensitivity."
    assert "no_overclaim" in failed(ins, travelco)


def test_unretrieved_source_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["source_references"].append("Partner Configuration - StageTix v1.0")
    assert failed(ins, travelco) == ["sources_retrieved"]


def test_missing_labels_fail(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["evidence"] = [e.replace("[Data] ", "") for e in ins["evidence"]]
    assert failed(ins, travelco) == ["evidence_labels"]


def test_high_confidence_needs_supported_hypothesis(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    for h in ins["hypotheses"]:
        h["status"] = "inconclusive"
    assert failed(ins, travelco) == ["hypotheses_have_status"]


def test_driver_must_match_change_log(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["driver_class"] = "checkout_ux"
    assert failed(ins, travelco) == ["driver_consistent_with_change_log"]


def test_schema_error_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    del ins["limitations"]
    assert "schema_valid" in failed(ins, travelco)


def test_no_insight_fails(travelco):
    inc, ctx = travelco
    assert run_checks(None, inc, ctx)["failed"] == ["investigation_completed"]


# Regressions found in the first live run (H2): these were false FAILs.
def test_negated_overclaim_passes(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["likely_reason"] = "The drop coincides with the tariff increase, though this is not proven."
    assert failed(ins, travelco) == []


def test_refuted_hypothesis_may_use_causal_wording(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["hypotheses"][1]["statement"] = "A market-wide tracking issue caused the drop."
    assert failed(ins, travelco) == []


def test_supported_hypothesis_causal_wording_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["hypotheses"][0]["statement"] = "The tariff increase caused the drop."
    assert failed(ins, travelco) == ["no_overclaim"]


def test_date_range_end_is_not_a_number(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["evidence"][0] += " Week 2026-10-13..10-19 was the last normal week."
    assert failed(ins, travelco) == []


def test_short_dates_are_not_numbers(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["evidence"][0] += " Daily values on 20 and 21 Oct; school holidays 10-12 to 10-25; step on 10-21."
    assert failed(ins, travelco) == []


def test_invented_range_still_fails(good_insight, travelco):
    ins = copy.deepcopy(good_insight)
    ins["evidence"][0] += " Since then about 600-750 offers per day."
    assert failed(ins, travelco) == ["numbers_grounded"]
