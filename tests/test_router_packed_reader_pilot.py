import pytest

from scripts.router_packed_reader_pilot import (
    calibrate_packed, load_groups, map_span, metrics, pack, packed_candidate, run_packed_reader,
)
from src.core.answerability_evidence_adapter import Span


def test_fixture_disjoint_groups():
    rows, digest = load_groups()
    assert len(rows) == 16 and len(digest) == 64
    assert {r["domain"] for r in rows if r["split"] == "development"}.isdisjoint(
        r["domain"] for r in rows if r["split"] == "evaluation")


def test_exact_span_mapping_is_order_invariant():
    sentences = ["Kho khô.", "Bàn sạch.", "Cửa đỏ."]
    for order in ([0, 1, 2], [2, 1, 0]):
        context, ranges = pack(sentences, order)
        assert map_span(context, ranges, "Bàn sạch") == 1


@pytest.mark.parametrize("text", ["Kho", "khô.\\n\\nBàn", "không có", ""])
def test_ambiguous_boundary_and_missing_spans_rejected(text):
    context, ranges = pack(["Kho khô.", "Bàn sạch.", "Kho mát."], [0, 1, 2])
    assert map_span(context, ranges, text.replace("\\n", "\n")) is None


def test_two_order_consensus_and_conservative_margin():
    sentences = ["Kho khô.", "Bàn sạch.", "Cửa đỏ."]
    assert packed_candidate(sentences, [Span(2, "Bàn sạch"), Span(1, "Bàn sạch")]) == {
        "index": 1, "margin": 1, "order_ids": [1, 1]}
    assert packed_candidate(sentences, [Span(2, "Bàn sạch"), Span(1, "Cửa đỏ")])["index"] is None


def test_calibration_includes_wrong_positive_and_null():
    rows = [{"expected": i % 3 if i < 4 else None,
             "packed": {"index": 2, "margin": i}} for i in range(8)]
    assert calibrate_packed(rows) == 7.25
    assert metrics([dict(r, pairwise=None) for r in rows], 7.25, "packed") == {
        "answerable_correct": 0, "negative_correct": 4, "wrong_accepted": 0}


def test_pilot_uses_same_reader_and_fixed_inference_budget():
    class Reader:
        threshold = 0.0

        def prepare(self, pairs):
            return pairs, sum(len(q.split()) + len(s.split()) for q, s in pairs)

        def score(self, items, deadline):
            return [Span(-1.0, context.split("\n\n")[0]) for _, context in items]

    result = run_packed_reader(Reader())
    assert result["complete"] and result["encoded_pairs"] == 80
    assert len(result["rows"]) == 16 and not result["production_approved"]
    assert not result["candidate_screen_passed"]
