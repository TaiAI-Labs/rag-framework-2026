import pytest

from src.core.nli_evidence_pilot import LABELS
from src.core.nli_reverse_diagnostic import compare_reverse_views


def fixture():
    cases = [{"id": f"{i}-{label}", "domain": str(i), "label": label}
             for i in range(12) for label in LABELS]
    scores = [[float(label == c["label"]) * 3 for label in LABELS] for c in cases]
    return cases, scores


def test_reverse_neutral_does_not_veto_asymmetric_entailment():
    cases, scores = fixture()
    report = compare_reverse_views(cases, scores, [[0, 3, 0]] * 36)
    assert report["accepted_entailment"] == 12
    assert report["passed"] and not report["production_approved"]


def test_reverse_contradiction_veto_without_relabeling():
    cases, scores = fixture()
    scores[2] = [3, 0, 0]
    reverse = [[0, 3, 0] for _ in cases]
    reverse[2] = [0, 0, 3]
    report = compare_reverse_views(cases, scores, reverse)
    assert report["false_entailment"] == 0
    assert report["veto_count"] == 1
    assert report["per_label_correct"]["contradiction"] == 11


def test_veto_can_reduce_true_coverage():
    cases, scores = fixture()
    report = compare_reverse_views(cases, scores, [[0, 0, 3]] * 36)
    assert report["accepted_entailment"] == 0
    assert not report["passed"]


def test_incomplete_reverse_rejected():
    cases, scores = fixture()
    with pytest.raises(ValueError):
        compare_reverse_views(cases, scores, scores[:-1])
