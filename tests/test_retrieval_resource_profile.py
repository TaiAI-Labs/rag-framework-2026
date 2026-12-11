"""Synthetic contract tests; no service, model or private data required."""
from copy import deepcopy

import pytest

from scripts.benchmark_retrieval_load import LEVELS, ROUTES
from scripts.benchmark_retrieval_resource import evaluate_profile
from scripts.retrieval_resource_profile import ARMS, PHASES, configuration, parse_rss, validate_phases


def reports():
    return {
        arm: {"mode": "legacy_guarded", "documents": 100000, "resource_arm": arm,
              "resource_configuration": configuration(arm),
              "resource_phases": [{"phase": p, "current_rss_bytes": 1024,
                                   "peak_rss_bytes": 2048} for p in PHASES],
              "levels": [{"workers": n, "queries": 80, "invalid_results": 0,
                          "target_recall_at_5": 1.0, "p95_ms": 1.0, "throughput_qps": 1.0,
                          "by_route": {route: {"queries": 20, "target_recall_at_5": 1.0}
                                       for route in ROUTES}} for n in LEVELS]}
        for arm in ARMS
    }


def test_single_factor_arms():
    base = configuration("baseline")
    for arm in ("compact_only", "adaptive_only", "cache_only"):
        assert sum(v != base[k] for k, v in configuration(arm).items()) == 1
    assert all(configuration(arm)["guarded"] for arm in ARMS)
    assert sum(v != base[k] for k, v in configuration("combined").items()) == 3


def test_rss_parser():
    assert parse_rss("Name:\tpython\nVmRSS:\t123 kB\n") == 123 * 1024


@pytest.mark.parametrize("text", ["", "VmRSS: -1 kB", "VmRSS: 0 kB", "VmRSS: 2 MB",
                                  "VmRSS: 2 kB\nVmRSS: 3 kB", "VmRSS: x kB"])
def test_reject_invalid_rss(text):
    with pytest.raises(ValueError):
        parse_rss(text)


def test_phase_contract():
    rows = reports()["baseline"]["resource_phases"]
    validate_phases(rows)
    with pytest.raises(ValueError):
        validate_phases(rows[:-1])
    bad = deepcopy(rows)
    bad[-1]["peak_rss_bytes"] = 1024
    with pytest.raises(ValueError):
        validate_phases(bad)


def test_profile_accepts_complete_synthetic_report():
    assert evaluate_profile(reports()) == []


@pytest.mark.parametrize("arm", list(ARMS))
def test_missing_arm_is_rejected(arm):
    rows = reports()
    del rows[arm]
    with pytest.raises(ValueError, match="Incomplete resource arms"):
        evaluate_profile(rows)


def test_identity_mismatch():
    rows = reports()
    rows["compact_only"]["resource_configuration"] = configuration("baseline")
    with pytest.raises(ValueError, match="Mismatched resource arm"):
        evaluate_profile(rows)


def test_guarded_quality_regression_retained():
    rows = reports()
    row = rows["compact_only"]["levels"][0]
    row["target_recall_at_5"] = 0.9
    for route in ROUTES:
        row["by_route"][route]["target_recall_at_5"] = 0.9
    assert evaluate_profile(rows)


def test_invalid_results_retained():
    rows = reports()
    rows["cache_only"]["levels"][0]["invalid_results"] = 1
    assert evaluate_profile(rows)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -1, True])
def test_invalid_performance_is_rejected(value):
    rows = reports()
    rows["baseline"]["levels"][0]["p95_ms"] = value
    with pytest.raises(ValueError, match="Invalid resource performance"):
        evaluate_profile(rows)


def test_inconsistent_hits_are_rejected():
    rows = reports()
    rows["adaptive_only"]["levels"][0]["target_recall_at_5"] = 0.9
    with pytest.raises(ValueError, match="Inconsistent resource recall"):
        evaluate_profile(rows)
