"""Typed value checks and grouped development fail-closed contract."""
import pytest

from src.core.answerability_evidence_adapter import Span
from src.core.typed_evidence_verifier import (
    TypedPolicy, calibrate_groups, candidate_scores, requested_type, select_typed,
    span_has_value, typed_candidate,
)


@pytest.mark.parametrize("question, kind", [
    ("Cần đợi bao lâu?", "duration"),
    ("Tỷ lệ chiết khấu là bao nhiêu phần trăm?", "percent"),
    ("Nhiệt độ thiết bị là bao nhiêu?", "temperature"),
    ("Dung tích hộp là bao nhiêu lít?", "volume"),
    ("Công suất máy là bao nhiêu watt?", "power"),
    ("Ai phụ trách?", None),
])
def test_requested_type(question, kind):
    assert requested_type(question) == kind


def test_span_must_contain_matching_value():
    assert span_has_value("duration", "Chờ 12 giờ.", "12")
    assert not span_has_value("duration", "Chờ 12 giờ, giá 20 đồng.", "20")
    assert not span_has_value("mass", "Chờ 12 giờ.", "12")
    assert not span_has_value("duration", "Chờ 12 giờ.", "24")
    assert span_has_value("percent", "Giảm 15%.", "15%")
    assert span_has_value("temperature", "Nhiệt độ 25 độ C.", "25")


def test_typed_candidates_use_span_and_query_overlap():
    choices = {"a": ("a", "Hộp đựng bút có dung tích 3 lít."),
               "b": ("b", "Hộp đựng bút có khối lượng 8 kg.")}
    spans = {"a": Span(3, "3 lít"), "b": Span(9, "8 kg")}
    semantic = {"a": 2, "b": 9}
    scores = candidate_scores("Hộp đựng bút có dung tích bao nhiêu lít?", choices, semantic, spans)
    assert set(scores) == {"a"}
    assert select_typed(scores, 0.5) == ("a",)
    assert typed_candidate("Hộp đựng bút có dung tích bao nhiêu lít?",
                           choices, semantic, spans, TypedPolicy(0.5, False), ()) == ()
    assert typed_candidate("Bất kỳ", choices, semantic, spans, TypedPolicy(0.5, False), ("b",)) == ("b",)
    with pytest.raises(ValueError):
        candidate_scores("Bất kỳ", choices, {"a": 1}, spans)


def test_group_cross_validation_and_nulls():
    groups = [{"domain": str(i), "expected": expected, "scores": scores}
              for i in range(6)
              for expected, scores in (("a", {"a": 0.9, "b": 0.3}), (None, {"b": 0.4}))]
    policy, metrics = calibrate_groups(groups)
    assert policy.qualified
    assert metrics["cv_positive_correct"] == 6
    assert metrics["cv_null_correct"] == 6
    groups[1]["scores"] = {"b": 0.99}
    policy, metrics = calibrate_groups(groups)
    assert not policy.qualified
    assert metrics["cv_wrong_answers"] == 1
    assert select_typed({"a": 0.8, "b": 0.79}, 0.5) == ()
    with pytest.raises(ValueError):
        calibrate_groups(groups[:-1])


@pytest.mark.parametrize("kind, sentence, span, expected", [
    ("duration", "Chờ 12 giờ; giá 12 đồng.", "12 đồng", False),
    ("duration", "Chờ 12 giờ; giá 12 đồng.", "12", False),
    ("duration", "Chờ 12 giờ; giá 12 đồng.", "12 giờ", True),
    ("duration", "Chờ 12 giờ.", "2", False),
    ("duration", "Chờ 112 giờ.", "12", False),
    ("duration", "Chờ 12 giờ hoặc 24 giờ.", "12 giờ hoặc 24 giờ", False),
    ("duration", "Chờ 12 giờ; giá 20 đồng.", "12 giờ", True),
    ("temperature", "Nhiệt độ 25 độ C; giá 25 đồng.", "25 đồng", False),
])
def test_span_value_requires_unique_exact_numeric_location(kind, sentence, span, expected):
    assert span_has_value(kind, sentence, span) is expected
