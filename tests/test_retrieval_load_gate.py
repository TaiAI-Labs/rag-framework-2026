from copy import deepcopy

import pytest

from scripts.benchmark_retrieval_load import (
    LEVELS, MODES, ROUTES, evaluate_reports, parse_worker_failure, worker_lifecycle,
)


def make_reports():
    reports = {}
    for mode in MODES:
        recall = 0.5 if not mode.endswith("_guarded") else 0.95
        reports[mode] = {"mode": mode, "documents": 100000, "levels": [
            {"workers": n, "queries": 80, "invalid_results": 0,
             "target_recall_at_5": recall,
             "by_route": {route: {"queries": 20, "target_recall_at_5": recall} for route in ROUTES}}
            for n in LEVELS]}
    return reports


def test_original_failure_remains_visible_and_guarded_has_strict_gate():
    reports = make_reports()
    result = evaluate_reports(reports, 100000)
    assert not result["original_comparison_passed"] and result["passed"]
    bad = deepcopy(reports)
    bad["combined_guarded"]["levels"][0]["by_route"]["short"]["target_recall_at_5"] = 0.75
    bad["combined_guarded"]["levels"][0]["target_recall_at_5"] = 0.9
    assert not evaluate_reports(bad, 100000)["passed"]
    bad = deepcopy(reports)
    bad["legacy_guarded"]["levels"][0]["target_recall_at_5"] = 0.7875
    for route, recall in zip(ROUTES, (0.75, 0.8, 0.8, 0.8)):
        bad["legacy_guarded"]["levels"][0]["by_route"][route]["target_recall_at_5"] = recall
    assert not evaluate_reports(bad, 100000)["passed"]
    bad = deepcopy(reports)
    bad["legacy"]["levels"][0]["invalid_results"] = 1
    assert not evaluate_reports(bad, 100000)["passed"]


def test_load_error_is_logged_and_not_retried(capsys):
    import json
    from scripts.benchmark_retrieval_load import run_level

    class FailingRetriever:
        calls = 0

        def hybrid_search(self, *args, **kwargs):
            self.calls += 1
            raise OSError("private text must not be logged")

    retriever = FailingRetriever()
    with pytest.raises(OSError):
        run_level(retriever, [("abc", "target", 1)], 1)
    assert retriever.calls == 1
    line = capsys.readouterr().err.strip()
    assert line.startswith("RAG_LOAD_FAILURE ")
    assert "private text" not in line
    row = json.loads(line.removeprefix("RAG_LOAD_FAILURE "))
    assert row["workers"] == 1 and row["exception"] == "OSError"



class CleanupProbe:
    def __init__(self, delete_error=None, close_error=None):
        self.calls = []
        self.delete_error, self.close_error = delete_error, close_error

    def delete_collection(self, name):
        self.calls.append(("delete", name))
        if self.delete_error:
            raise self.delete_error
        return True

    def close(self):
        self.calls.append(("close",))
        if self.close_error:
            raise self.close_error


def test_lifecycle_success_has_no_failure_diagnostics(capsys):
    probe = CleanupProbe()
    with worker_lifecycle(probe, probe, "isolated") as state:
        state["report"] = {"mode": "legacy"}
    assert probe.calls == [("delete", "isolated"), ("close",)]
    assert capsys.readouterr().err == ""


def test_lifecycle_rejects_negative_delete_acknowledgement(capsys):
    probe = CleanupProbe()
    probe.delete_collection = lambda name: False
    with pytest.raises(RuntimeError, match="confirm"):
        with worker_lifecycle(probe, probe, "isolated"):
            pass
    assert probe.calls == [("close",)]
    row = parse_worker_failure(capsys.readouterr().err, "legacy", 10000, 1)
    assert [item["phase"] for item in row["phase_diagnostics"]] == ["delete_collection"]


def test_lifecycle_preserves_primary_and_reports_both_cleanup_failures(capsys):
    probe = CleanupProbe(TimeoutError("private delete text"), OSError("private close text"))
    primary = ValueError("private primary text")
    with pytest.raises(ValueError) as info:
        with worker_lifecycle(probe, probe, "isolated") as state:
            state["phase"] = "query_level_20"
            raise primary
    assert info.value is primary
    assert probe.calls == [("delete", "isolated"), ("close",)]
    stderr = capsys.readouterr().err
    assert "private" not in stderr
    row = parse_worker_failure(stderr, "combined_guarded", 10000, 1)
    assert [d["phase"] for d in row["phase_diagnostics"]] == [
        "query_level_20", "delete_collection", "close_store"]
    assert "completed_measurement" not in row


@pytest.mark.parametrize("delete_fails", [True, False])
def test_completed_measurement_retained_but_cleanup_failure_still_raises(capsys, delete_fails):
    error = TimeoutError("cleanup")
    probe = CleanupProbe(error if delete_fails else None, None if delete_fails else error)
    measurement = {"mode": "combined_guarded", "documents": 10000,
                   "levels": [{"workers": n} for n in LEVELS]}
    with pytest.raises(TimeoutError) as info:
        with worker_lifecycle(probe, probe, "isolated") as state:
            state["report"] = measurement
    assert info.value is error
    assert probe.calls == [("delete", "isolated"), ("close",)]
    row = parse_worker_failure(capsys.readouterr().err, "combined_guarded", 10000, 1)
    assert row["reason"] == "worker_failed" and row["returncode"] == 1
    assert row["completed_measurement"] == measurement
    assert row["phase_diagnostics"][0]["phase"] == (
        "delete_collection" if delete_fails else "close_store")


def test_partial_measurement_cannot_be_relabelled_as_completed(capsys):
    probe = CleanupProbe(TimeoutError())
    with pytest.raises(TimeoutError):
        with worker_lifecycle(probe, probe, "isolated") as state:
            state["report"] = {"mode": "combined_guarded", "documents": 10000,
                               "levels": [{"workers": 1}]}
    with pytest.raises(ValueError, match="coverage"):
        parse_worker_failure(capsys.readouterr().err, "combined_guarded", 10000, 1)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1, 1.1, True, "0.5", 0.501])
def test_invalid_unguarded_recall_cannot_hide_original_failure(value):
    reports = make_reports()
    reports["legacy"]["levels"][0]["target_recall_at_5"] = value
    with pytest.raises(ValueError, match="[Rr]ecall|Invalid recall"):
        evaluate_reports(reports, 100000)


def test_aggregate_recall_must_match_route_hit_counts():
    reports = make_reports()
    reports["combined"]["levels"][0]["by_route"]["short"]["target_recall_at_5"] = 0.6
    with pytest.raises(ValueError, match="Inconsistent aggregate recall"):
        evaluate_reports(reports, 100000)


@pytest.mark.parametrize("value", [-1, 81, False, 0.0])
def test_invalid_result_count_must_be_bounded_integer(value):
    reports = make_reports()
    reports["legacy"]["levels"][0]["invalid_results"] = value
    with pytest.raises(ValueError, match="Invalid result count"):
        evaluate_reports(reports, 100000)


@pytest.mark.parametrize("field,value", [("mode", "combined"), ("documents", 50000)])
def test_report_identity_must_match_expected_mode_and_size(field, value):
    reports = make_reports()
    reports["legacy"][field] = value
    with pytest.raises(ValueError, match="Mismatched worker report identity"):
        evaluate_reports(reports, 100000)


@pytest.mark.parametrize("extra", [True, False])
def test_mode_coverage_must_be_exact(extra):
    reports = make_reports()
    if extra:
        reports["unexpected"] = reports["legacy"]
    else:
        del reports["legacy"]
    with pytest.raises(ValueError, match="mode coverage"):
        evaluate_reports(reports, 100000)


def test_valid_original_and_guarded_comparisons_keep_existing_thresholds():
    reports = make_reports()
    for mode in MODES:
        for row in reports[mode]["levels"]:
            recall = 0.8 if mode.startswith("legacy") or mode.endswith("_guarded") else 0.75
            row["target_recall_at_5"] = recall
            for route in ROUTES:
                row["by_route"][route]["target_recall_at_5"] = recall
    result = evaluate_reports(reports, 100000)
    assert result["original_comparison_passed"] and result["passed"]
