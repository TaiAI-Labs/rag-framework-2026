"""Matched NLI agreement diagnostic, not an alternative production gate."""
import math

from src.core.nli_evidence_pilot import LABELS, MIN_MARGIN, evaluate


def _validated_rows(cases, report):
    expected = {case["id"]: case["label"] for case in cases}
    rows = report.get("rows")
    if (not isinstance(rows, list) or len(rows) != len(expected)
            or any(not isinstance(row, dict) for row in rows)
            or {row.get("id") for row in rows} != set(expected)
            or report.get("min_margin") != MIN_MARGIN
            or report.get("total") != len(expected)):
        raise ValueError("Incomplete matched NLI report")
    by_id = {}
    for row in rows:
        predicted, margin = row.get("predicted"), row.get("margin")
        if (row.get("expected") != expected[row["id"]] or predicted not in LABELS
                or type(margin) not in (int, float) or not math.isfinite(margin)
                or margin < 0 or type(row.get("accepted")) is not bool
                or row["accepted"] != (predicted == "entailment" and margin >= MIN_MARGIN)):
            raise ValueError("Invalid matched NLI row")
        by_id[row["id"]] = row
    correct = {label: sum(row["expected"] == label and row["predicted"] == label
                          for row in rows) for label in LABELS}
    accepted_true = sum(row["accepted"] and row["expected"] == "entailment" for row in rows)
    accepted_false = sum(row["accepted"] and row["expected"] != "entailment" for row in rows)
    if (report.get("correct") != sum(correct.values())
            or report.get("per_label_correct") != correct
            or report.get("accepted_entailment") != accepted_true
            or report.get("false_entailment") != accepted_false):
        raise ValueError("Matched NLI aggregate mismatch")
    return by_id


def compare_consensus(cases, baseline, candidate):
    """Measure fixed intersection on identical IDs/labels, without new inference.

    Disagreement is abstention, never relabelled neutral. Report explicitly
    separate classification coverage and entailment acceptance. Exposed
    evaluation labels are used only to score this diagnostic.
    """
    evaluate(cases, [[0, 0, 0]] * len(cases))
    a, b = (_validated_rows(cases, report) for report in (baseline, candidate))
    rows = []
    for case in cases:
        key, expected = case["id"], case["label"]
        first, second = a[key], b[key]
        agreed = first["predicted"] == second["predicted"]
        rows.append({"id": key, "expected": expected,
                     "baseline_prediction": first["predicted"],
                     "candidate_prediction": second["predicted"],
                     "consensus_prediction": first["predicted"] if agreed else None,
                     "baseline_accepted": first["accepted"],
                     "candidate_accepted": second["accepted"],
                     "consensus_accepted": first["accepted"] and second["accepted"]})
    correct = {label: sum(row["expected"] == label and row["consensus_prediction"] == label
                          for row in rows) for label in LABELS}
    true = sum(row["consensus_accepted"] and row["expected"] == "entailment" for row in rows)
    false_ids = [row["id"] for row in rows if row["consensus_accepted"]
                 and row["expected"] != "entailment"]
    agreed = sum(row["consensus_prediction"] is not None for row in rows)
    return {"scope": "matched_two_model_consensus_diagnostic", "complete": True,
            "total": len(rows), "agreed": agreed, "disagreed": len(rows) - agreed,
            "correct": sum(correct.values()), "per_label_correct": correct,
            "accepted_entailment": true, "false_entailment": len(false_ids),
            "false_acceptance_case_ids": false_ids,
            "single_model_acceptance": sum(row["baseline_accepted"] != row["candidate_accepted"]
                                           for row in rows),
            "screen_passed": all(n >= 10 for n in correct.values()) and true >= 10 and not false_ids,
            "additional_model_calls": 0, "rows": rows,
            "semantic_verified": False, "production_approved": False}
