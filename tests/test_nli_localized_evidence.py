import pytest

from src.core.nli_localized_evidence import compare_localized, localized_decision, segments

E, N, C = [3, 0, 0], [0, 3, 0], [0, 0, 3]


def test_segmentation_preserves_decimal_and_punctuation():
    assert segments("Có 2.5 kg; Có 3 kg. Kho mở.") == ("Có 2.5 kg;", "Có 3 kg.", "Kho mở.")


@pytest.mark.parametrize("full,parts,accepted", [
    (E, [E, N], True), (E, [E, C], False), (E, [N, N], False),
    (N, [E], False), (E, [[.2, .1, 0]], False),
])
def test_filter_only_abstains(full, parts, accepted):
    row = localized_decision(full, parts)
    assert row["accepted"] is accepted
    assert not row["accepted"] or row["full_accepted"]


def cases():
    return [{"id": label, "premise": "Câu một. Câu hai.", "hypothesis": label,
             "label": label} for label in ("entailment", "neutral", "contradiction")]


def test_compare_keeps_classifier_and_counts_false_accepts():
    def scorer(part, hypothesis):
        return E if hypothesis == "entailment" else C
    result = compare_localized(cases(), [E, N, E], scorer, minimum=1)
    assert result["full_context"] == {"accepted_entailment": 1, "false_entailment": 1}
    assert result["localized"] == {"accepted_entailment": 1, "false_entailment": 0}
    assert result["additional_scored_pairs"] == 6
    assert not result["passed"]  # unchanged classifier misclassified contradiction
    assert not result["production_approved"]


def test_budget_rejected_before_scoring():
    with pytest.raises(ValueError, match="before scoring"):
        compare_localized(cases(), [E, N, C], lambda *args: pytest.fail("dispatch"),
                          minimum=1, pair_budget=5)


def test_single_segment_reuses_full_score():
    rows = [dict(c, premise="Một câu.") for c in cases()]
    result = compare_localized(rows, [E, N, C], lambda *args: pytest.fail("duplicate"),
                               minimum=1)
    assert result["additional_scored_pairs"] == 0 and result["passed"]


def test_invalid_margin_and_segment_budget():
    with pytest.raises(ValueError):
        localized_decision(E, [E], min_margin=.1)
    with pytest.raises(ValueError):
        segments("Câu. " * 9)
