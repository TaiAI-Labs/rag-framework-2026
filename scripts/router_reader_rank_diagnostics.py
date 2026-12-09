"""Post-dispatch ranking attribution on authored router fixtures only.

Never pass gold fragments, gold candidate IDs or this report to a model,
calibrator or production selector. Exact single-sentence answer coverage is
a benchmark proxy, not a semantic entailment judgment.
"""
import math
from pathlib import Path
import unicodedata

from src.core.local_sentence_adapter import sentence_choices

READER_GAP = 0.5


def _normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _rank(scores, expected, threshold, *, gap_floor=0.0):
    if (not scores or not math.isfinite(threshold)
            or not expected <= set(scores)
            or any(type(value) not in (float, int) or not math.isfinite(value)
                   for value in scores.values())):
        raise ValueError("Invalid ranking diagnostic scores")
    ranked = sorted(scores, key=lambda key: (-scores[key], key))
    top = ranked[0]
    gap = scores[top] - scores[ranked[1]] if len(ranked) > 1 else None
    best = next((key for key in ranked if key in expected), None)
    passes = scores[top] >= threshold and (gap is None or gap >= gap_floor)
    if best is None:
        reason = "no_gold_candidate"
    elif scores[best] < threshold:
        reason = "gold_below_threshold"
    elif top not in expected:
        reason = "nongold_ranked_first"
    elif gap is not None and gap < gap_floor:
        reason = "gold_top_ambiguous"
    else:
        reason = "gold_top_qualifies"
    return {"reason": reason, "top_id": top, "top_score": scores[top],
            "top_is_gold": top in expected, "top_passes_policy": passes,
            "gold_best_id": best, "gold_best_rank": ranked.index(best) + 1 if best is not None else None,
            "gold_best_score": scores[best] if best is not None else None,
            "gold_threshold_delta": scores[best] - threshold if best is not None else None,
            "top_gap": gap, "threshold": threshold, "gap_floor": gap_floor}


def reader_rank_diagnostics(payload, case, diagnostics, calibration):
    """Attribute the two existing reader score maps without more inference."""
    if not diagnostics or "reader" not in diagnostics:
        return {"status": "not_reader"}
    if diagnostics.get("completed") is not True:
        return {"status": "incomplete_reader"}
    if payload is None:
        raise ValueError("Completed reader without captured payload")
    choices = sentence_choices(payload)
    sources = {e.citation_id: Path(e.logical_key).stem for e in payload.evidence}
    semantic, reader = diagnostics["semantic_scores"], diagnostics["qa_margins"]
    if not choices or set(semantic) != set(choices) or set(reader) != set(choices):
        raise ValueError("Incomplete reader ranking coverage")
    wanted = set(case["sources"])
    fragments = [_normalize(fragment) for fragment in case["evidence"]]
    negative = "negative" in case["tags"]
    expected = {key for key, (cid, text) in choices.items()
                if not negative and wanted == {sources[cid]} and fragments
                and all(fragment in _normalize(text) for fragment in fragments)}
    sem = _rank(semantic, expected, calibration["semantic"]["balanced"]["threshold"])
    qa = _rank(reader, expected, calibration["qa"]["threshold"], gap_floor=READER_GAP)
    status = "negative" if negative else "single_sentence_gold" if expected else "no_single_sentence_gold"
    return {"status": status, "gold_ids": sorted(expected), "candidate_count": len(choices),
            "semantic": sem, "qa": qa,
            "same_top": sem["top_id"] == qa["top_id"],
            "both_gold_top": sem["top_is_gold"] and qa["top_is_gold"],
            "both_top_qualify": sem["top_passes_policy"] and qa["top_passes_policy"]}


def summarize_reader_ranks(rows):
    """Descriptive report only; never changes any existing quality gate."""
    population = [r for r in rows if r["route"] == "balanced" and not r["correct"]]
    statuses, reasons = {}, {"semantic": {}, "qa": {}}
    for row in population:
        diagnostic = row.get("reader_rank", {})
        status = diagnostic.get("status", "missing_diagnostic")
        statuses[status] = statuses.get(status, 0) + 1
        if status == "single_sentence_gold":
            for mode, counts in reasons.items():
                reason = diagnostic[mode]["reason"]
                counts[reason] = counts.get(reason, 0) + 1
    negatives = [r["reader_rank"] for r in rows if r["route"] == "negative"
                 and r.get("reader_rank", {}).get("status") == "negative"]
    return {"scope": "post_dispatch_authored_reader_rank_attribution",
            "failed_balanced_cases": len(population), "coverage": statuses,
            "reason_counts": reasons, "negative_reader_cases": len(negatives),
            "negative_semantic_top_qualifies": sum(r["semantic"]["top_passes_policy"] for r in negatives),
            "negative_qa_top_qualifies": sum(r["qa"]["top_passes_policy"] for r in negatives),
            "additional_model_calls": 0, "production_approved": False}
