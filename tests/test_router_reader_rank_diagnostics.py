from types import SimpleNamespace

import pytest

from scripts.router_reader_rank_diagnostics import reader_rank_diagnostics, summarize_reader_ranks


def fixture():
    payload = SimpleNamespace(evidence=(
        SimpleNamespace(citation_id="S1", logical_key="manual.md", text="Thời hạn 36 giờ."),
        SimpleNamespace(citation_id="S2", logical_key="other.md", text="Thời hạn 36 giờ. Chu kỳ 24 giờ."),
    ))
    case = {"tags": ["balanced"], "sources": ["manual"], "evidence": ["36 giờ"]}
    scores = {"S1.1": 2.0, "S2.1": 1.0, "S2.2": 0.0}
    diagnostics = {"reader": "qa", "completed": True,
                   "semantic_scores": dict(scores), "qa_margins": dict(scores)}
    calibration = {"semantic": {"balanced": {"threshold": 0.5}}, "qa": {"threshold": 0.5}}
    return payload, case, diagnostics, calibration


@pytest.mark.parametrize("scores,reason", [
    ((2.0, 1.0, 0.0), "gold_top_qualifies"),
    ((0.0, 1.0, -1.0), "gold_below_threshold"),
    ((1.0, 2.0, 0.0), "nongold_ranked_first"),
    ((2.0, 1.8, 0.0), "gold_top_ambiguous"),
])
def test_reader_rank_reasons(scores, reason):
    payload, case, diagnostic, calibration = fixture()
    diagnostic["qa_margins"] = dict(zip(diagnostic["qa_margins"], scores))
    row = reader_rank_diagnostics(payload, case, diagnostic, calibration)
    assert row["status"] == "single_sentence_gold"
    assert row["gold_ids"] == ["S1.1"]  # Same literal in an unauthorized gold source is not gold.
    assert row["qa"]["reason"] == reason
    assert row["semantic"]["reason"] == "gold_top_qualifies"


def test_multisource_and_negative_not_misclassified():
    payload, case, diagnostic, calibration = fixture()
    case["sources"] = ["manual", "other"]
    assert reader_rank_diagnostics(payload, case, diagnostic, calibration)["status"] == "no_single_sentence_gold"
    case.update(tags=["negative"], sources=[], evidence=[])
    row = reader_rank_diagnostics(payload, case, diagnostic, calibration)
    assert row["status"] == "negative" and row["gold_ids"] == []
    assert row["qa"]["top_passes_policy"]
    assert row["qa"]["reason"] == "no_gold_candidate"


def test_missing_or_partial_reader_is_explicit():
    payload, case, diagnostic, calibration = fixture()
    assert reader_rank_diagnostics(payload, case, None, calibration)["status"] == "not_reader"
    diagnostic["completed"] = False
    assert reader_rank_diagnostics(payload, case, diagnostic, calibration)["status"] == "incomplete_reader"


@pytest.mark.parametrize("damage", ["missing", "nan", "no_payload"])
def test_invalid_completed_score_coverage_rejected(damage):
    payload, case, diagnostic, calibration = fixture()
    if damage == "missing":
        diagnostic["qa_margins"].pop("S1.1")
    elif damage == "nan":
        diagnostic["qa_margins"]["S1.1"] = float("nan")
    else:
        payload = None
    with pytest.raises(ValueError):
        reader_rank_diagnostics(payload, case, diagnostic, calibration)


def test_aggregate_counts_failure_only_and_negative_risk():
    args = fixture()
    row = reader_rank_diagnostics(*args)
    args[1].update(tags=["negative"], sources=[], evidence=[])
    negative = reader_rank_diagnostics(*args)
    result = summarize_reader_ranks([
        {"route": "balanced", "correct": False, "reader_rank": row},
        {"route": "balanced", "correct": True, "reader_rank": row},
        {"route": "balanced", "correct": False},
        {"route": "negative", "correct": True, "reader_rank": negative},
    ])
    assert result["failed_balanced_cases"] == 2
    assert result["coverage"] == {"single_sentence_gold": 1, "missing_diagnostic": 1}
    assert result["reason_counts"]["qa"] == {"gold_top_qualifies": 1}
    assert result["negative_reader_cases"] == result["negative_qa_top_qualifies"] == 1
    assert result["additional_model_calls"] == 0 and not result["production_approved"]
