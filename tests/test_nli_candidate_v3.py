import pytest

from scripts.benchmark_nli_candidate_v3 import OLD, V3, read_cases, validate_split


def test_v3_split_disjoint_and_balanced():
    cases = read_cases(V3)
    previous = [row for path in OLD for row in read_cases(path)]
    validate_split(cases, previous)


@pytest.mark.parametrize("field", ["id", "domain", "premise", "hypothesis"])
def test_v3_rejects_overlap(field):
    cases = read_cases(V3)
    previous = [{key: cases[0][key] if key == field else "old-only"
                 for key in ("id", "domain", "premise", "hypothesis")}]
    with pytest.raises(ValueError, match="overlaps"):
        validate_split(cases, previous)


def _reports():
    from src.core.nli_evidence_pilot import LABELS, evaluate
    cases = read_cases(V3)
    predictions = [[3 if label == case["label"] else 0 for label in LABELS]
                   for case in cases]
    return cases, evaluate(cases, predictions), predictions


def test_consensus_complete_and_no_extra_inference():
    from src.core.nli_consensus_diagnostic import compare_consensus
    cases, report, _ = _reports()
    result = compare_consensus(cases, report, report)
    assert result["correct"] == 36 and result["agreed"] == 36
    assert result["accepted_entailment"] == 12 and result["false_entailment"] == 0
    assert result["screen_passed"] and not result["production_approved"]
    assert result["additional_model_calls"] == 0


def test_consensus_preserves_disagreement_as_abstention():
    from src.core.nli_consensus_diagnostic import compare_consensus
    from src.core.nli_evidence_pilot import evaluate
    cases, baseline, scores = _reports()
    index = next(i for i, c in enumerate(cases) if c["label"] == "entailment")
    scores[index] = [0, 3, 0]
    result = compare_consensus(cases, baseline, evaluate(cases, scores))
    assert result["disagreed"] == 1 and result["correct"] == 35
    assert result["rows"][index]["consensus_prediction"] is None
    assert result["accepted_entailment"] == 11


def test_consensus_shared_false_acceptance_still_fails():
    from src.core.nli_consensus_diagnostic import compare_consensus
    from src.core.nli_evidence_pilot import evaluate
    cases, _, scores = _reports()
    index = next(i for i, c in enumerate(cases) if c["label"] == "neutral")
    scores[index] = [3, 0, 0]
    report = evaluate(cases, scores)
    result = compare_consensus(cases, report, report)
    assert result["false_entailment"] == 1 and not result["screen_passed"]


@pytest.mark.parametrize("damage", ["missing", "duplicate", "expected", "acceptance", "aggregate", "margin"])
def test_consensus_rejects_unmatched_reports(damage):
    from copy import deepcopy
    from src.core.nli_consensus_diagnostic import compare_consensus
    cases, baseline, _ = _reports()
    candidate = deepcopy(baseline)
    if damage == "missing":
        candidate["rows"].pop()
    elif damage == "duplicate":
        candidate["rows"][0] = candidate["rows"][1]
    elif damage == "expected":
        candidate["rows"][0]["expected"] = "invalid"
    elif damage == "acceptance":
        row = candidate["rows"][0]
        row["accepted"] = not row["accepted"]
    elif damage == "aggregate":
        candidate["correct"] = 0
    else:
        candidate["rows"][0]["margin"] = float("nan")
    with pytest.raises(ValueError):
        compare_consensus(cases, baseline, candidate)
