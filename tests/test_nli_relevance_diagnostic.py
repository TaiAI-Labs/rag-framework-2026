import pytest

from src.core.nli_evidence_pilot import LABELS
from src.core.nli_relevance_diagnostic import compare_relevance_views


def fixture():
    cases = [{"id": f"{i}-{label}", "domain": str(i), "label": label,
              "premise": "Kho gỗ cần khô. Cây cần nước.", "hypothesis": "Kho gỗ khô."}
             for i in range(12) for label in LABELS]
    full = [[3, 0, 0] for _ in cases]
    local = [[[0, 3, 0], [3, 0, 0]] for _ in cases]
    return cases, full, local


def test_unique_relevant_clause_selected():
    report = compare_relevance_views(*fixture())
    assert all(r["selected_clause"] == 1 for r in report["selection_rows"])
    assert report["candidate"]["per_label_correct"]["neutral"] == 12
    assert not report["production_approved"]


@pytest.mark.parametrize("hypothesis", ["Kho cây.", "Máy móc."])
def test_ties_and_no_overlap_keep_full(hypothesis):
    cases, full, local = fixture()
    for case in cases:
        case["hypothesis"] = hypothesis
    report = compare_relevance_views(cases, full, local)
    assert all(r["selected_clause"] is None for r in report["selection_rows"])
    assert report["candidate"]["correct"] == report["baseline_correct"]


def test_missing_local_scores_fail_closed():
    cases, full, local = fixture()
    local[0] = []
    with pytest.raises(ValueError):
        compare_relevance_views(cases, full, local)


def test_single_clause_uses_full():
    cases, full, _ = fixture()
    for case in cases:
        case["premise"] = "Kho gỗ cần khô."
    report = compare_relevance_views(cases, full, [[] for _ in cases])
    assert all(r["selected_clause"] is None for r in report["selection_rows"])
