import pytest

from benchmarks.run_dr_dep_02i import deletion, report


def test_no_pooled_deployment_claim():
    result = report()
    assert result["decision"] == "HOLD" and result["not_established"]
    assert result["02D"]["I4-Binding"] == result["02E_replay_D"]["auto"] == "6/16"
    assert result["02E_replay_D"]["review_only"] == "8/16"
    assert result["02F_paired_native_Tri"] == "0/31"
    assert result["02G_transfer_Field"] == "3/8"
    panels = result["02H_direct_Scope"]
    assert panels["scope"]["full"]["exact"] == "8/9"
    assert panels["scope"]["without"]["plans"]["exact"] == "4/5"
    assert panels["scope"]["without"]["orders"]["exact"] == "8/8"
    assert result["02H_scope_spans"]["positive_spans"] == 5
    assert panels["transfer"]["without"]["education"]["exact"] is None
    assert panels["transfer"]["full"]["ungraded"] == 2
    assert panels["wide"]["without"]["housing"]["fp"] is None
    assert result["02H_clock_complete_triples"] == {"Local": "16/24", "Event": "23/24"}


def test_ungraded_review_and_other_source_are_not_hits():
    row = {
        "id": "a",
        "family": "x",
        "truth": "?",
        "exact_alert": False,
        "alert": False,
        "review": True,
        "other_alert": True,
    }
    assert deletion([row])["full"] == {
        "exact": None,
        "fp": None,
        "ungraded": 1,
        "reviews": 1,
        "other_source": 1,
    }
    with pytest.raises(ValueError):
        deletion([row, row])
    with pytest.raises(ValueError):
        deletion([])
