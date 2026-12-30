import pytest

from benchmarks.run_dr_mf_transport import EXPECTED, gaps, validate_controls


def parity():
    return {
        "search": EXPECTED.copy(),
        "history": EXPECTED.copy(),
        "auto": EXPECTED.copy(),
        "corpus_hybrid": EXPECTED.copy(),
        **{
            tool: {"advertised": True, "calls": EXPECTED.copy()}
            for tool in ("search_latest", "time_travel_search", "routed_search")
        },
    }


def test_schema_and_behavior_are_independent():
    data = parity()
    validate_controls(data)
    assert not gaps(data)
    data["search_latest"]["advertised"] = False
    data["time_travel_search"]["calls"]["only_a"] = "rejected"
    data["routed_search"]["calls"]["invalid"] = "rejected"
    data["auto"]["none"] = "AB"
    assert gaps(data) == ["auto.none", "search_latest.schema", "time_travel_search.only_a"]


def test_empty_or_invalid_control_is_not_success():
    data = parity()
    data["search"]["none"] = "AB"
    with pytest.raises(ValueError, match="REST"):
        validate_controls(data)
    data = parity()
    data["routed_search"]["calls"]["all"] = ""
    with pytest.raises(ValueError, match="routed_search"):
        validate_controls(data)
