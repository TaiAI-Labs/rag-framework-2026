import pytest

from src.core.nli_subject_anchor import anchored_decision, anchor_terms, evaluate_anchors, select_anchor

E, N, C = [3, 0, 0], [0, 3, 0], [0, 0, 3]


def test_numeric_and_unit_terms_are_not_anchors():
    assert anchor_terms("Có 22 kg và hai lít") == set()


def test_subject_wins_over_wrong_number():
    clauses = ["Cây bạch đàn cao 8 mét.", "Cây thông đỏ cao 5 mét."]
    assert select_anchor(clauses, "Cây bạch đàn cao 5 mét.")[0] == 0
    result = anchored_decision(clauses, "Cây bạch đàn cao 5 mét.", E, [C, E])
    assert result["predicted"] == "contradiction" and not result["accepted"]


def test_unrelated_contradiction_does_not_veto_unique_anchor():
    clauses = ["Cây bạch đàn cao 8 mét.", "Cây thông đỏ cao 5 mét."]
    row = anchored_decision(clauses, "Cây bạch đàn cao 8 mét.", E, [E, C])
    assert row["accepted"] and row["anchor_index"] == 1


def test_full_contradiction_veto():
    row = anchored_decision(["Cây bạch đàn.", "Cây thông đỏ."], "Cây bạch đàn.", C, [E, N])
    assert not row["accepted"] and row["reason"] == "full_contradiction_veto"


@pytest.mark.parametrize("hypothesis", ["Cây cao 8 mét.", "Cây bạch đàn và cây thông đỏ."])
def test_ambiguous_anchor_abstains(hypothesis):
    row = anchored_decision(["Cây bạch đàn cao 8 mét.", "Cây thông đỏ cao 5 mét."],
                            hypothesis, E, [E, E])
    assert row["anchor_index"] is None and not row["accepted"]


def test_single_clause_reuses_full_score():
    assert anchored_decision(["Câu gốc."], "Câu gốc.", E, [])["accepted"]
    with pytest.raises(ValueError):
        anchored_decision(["Câu gốc."], "Câu gốc.", E, [E])


def test_incomplete_or_invalid_logits_fail_closed():
    with pytest.raises(ValueError):
        anchored_decision(["Câu một.", "Câu hai."], "Câu.", E, [E])
    with pytest.raises(ValueError):
        anchored_decision(["Câu một.", "Câu hai."], "Câu.", E, [E, [1]])


def test_metrics_preserve_baseline_and_no_promotion():
    premise = "Cây bạch đàn cao 8 mét. Cây thông đỏ cao 5 mét."
    cases = [{"id": name, "premise": premise, "hypothesis": hypothesis, "label": name}
             for name, hypothesis in [("entailment", "Cây bạch đàn cao 8 mét."),
                                      ("neutral", "Cây bạch đàn có hoa."),
                                      ("contradiction", "Cây bạch đàn cao 5 mét.")]]
    result = evaluate_anchors(cases, [E, N, E], [[E, C], [N, N], [C, E]], minimum=1)
    assert result["correct"] == 3 and result["passed"]
    assert result["baseline_false_entailment"] == 1 and result["false_entailment"] == 0
    assert not result["production_approved"]
