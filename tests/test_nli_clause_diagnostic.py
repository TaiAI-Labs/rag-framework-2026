import pytest

from src.core.nli_clause_diagnostic import compare_views, plan_clause_views
from src.core.nli_evidence_pilot import LABELS


def cases():
    return [{"id": f"{d}-{label}", "domain": str(d), "label": label,
             "premise": "Đối tượng A có 12 mục. Đối tượng B có 8 mục.",
             "hypothesis": "Đối tượng A có 8 mục."}
            for d in range(12) for label in LABELS]


def scores():
    return [[3 if i == j else 0 for i in range(3)]
            for _ in range(12) for j in range(3)]


def test_literal_views_preserve_decimal_and_punctuation():
    plans, count = plan_clause_views([{"premise": "Mức A là 2.5 bar; mức B là 3 bar.\nC đóng.",
                                       "hypothesis": "C đóng."}])
    assert plans == (("Mức A là 2.5 bar;", "mức B là 3 bar.", "C đóng."),)
    assert count == 3


def test_candidate_can_correct_full_error_without_synthetic_logits():
    full = scores()
    local = [[row, row] for row in full]
    full[2] = [4, 0, 0]
    result = compare_views(cases(), full, local)
    assert result["strongest_clause"]["correct"] == 36
    assert result["strongest_clause"]["passed"]
    assert result["extra_scored_pairs"] == 72
    assert not result["production_approved"]


def test_conflicting_clauses_do_not_pass_consensus_or_candidate():
    full = scores()
    local = [[row, row] for row in full]
    local[0] = [[4, 0, 0], [0, 0, 4]]
    result = compare_views(cases(), full, local)
    assert result["rows"][0]["decisive_conflict"]
    assert not result["rows"][0]["consensus_accepted"]
    assert result["strongest_clause"]["accepted_conflicting_clause_ids"] == ["0-entailment"]
    assert not result["strongest_clause"]["passed"]


def test_consensus_cannot_increase_baseline_entailment_acceptance():
    full = scores()
    local = [[row, row] for row in full]
    full[0] = [0, 3, 0]
    result = compare_views(cases(), full, local)
    assert result["conservative_consensus"]["accepted_entailment"] == 11
    assert not result["rows"][0]["consensus_accepted"]


def test_missing_scores_and_nonfinite_scores_rejected():
    full = scores()
    local = [[row, row] for row in full]
    local[0] = [[3, 0, 0]]
    with pytest.raises(ValueError, match="coverage"):
        compare_views(cases(), full, local)
    local[0] = [[3, 0, 0], [float("nan"), 0, 1]]
    with pytest.raises(ValueError):
        compare_views(cases(), full, local)


def test_single_clause_uses_baseline_without_extra_calls():
    rows = [dict(row, premise="Một câu.") for row in cases()]
    result = compare_views(rows, scores(), [[] for _ in rows])
    assert result["extra_scored_pairs"] == 0
    assert result["strongest_clause"]["correct"] == 36


def test_clause_and_aggregate_budget():
    row = {"premise": "A. B. C. D. E.", "hypothesis": "A."}
    with pytest.raises(ValueError, match="view limit"):
        plan_clause_views([row])
    with pytest.raises(ValueError, match="pair budget"):
        plan_clause_views([dict(row, premise="A. B. C. D.")] * 37)
