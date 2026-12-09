"""Bidirectional NLI diagnostic, never a production acceptance policy."""
from src.core.nli_evidence_pilot import decide, evaluate, MIN_MARGIN


def compare_reverse_views(cases, forward, reverse):
    """Veto forward entailment if reverse is decisively contradictory.

    Reverse entailment is not required: valid entailment can be asymmetric.
    This diagnostic never modifies logits or claims improved classification.
    """
    baseline = evaluate(cases, forward)
    if len(reverse) != len(cases):
        raise ValueError("Incomplete reverse inference")
    rows = []
    for case, fwd, rev in zip(cases, forward, reverse, strict=True):
        _, accepted, _ = decide(fwd)
        label, _, margin = decide(rev)
        veto = accepted and label == "contradiction" and margin >= MIN_MARGIN
        rows.append({"id": case["id"], "expected": case["label"],
                     "reverse_label": label, "veto": veto,
                     "accepted": accepted and not veto})
    true = sum(r["accepted"] and r["expected"] == "entailment" for r in rows)
    false = sum(r["accepted"] and r["expected"] != "entailment" for r in rows)
    return {"classification_unchanged": True,
            "per_label_correct": baseline["per_label_correct"],
            "accepted_entailment": true, "false_entailment": false,
            "veto_count": sum(r["veto"] for r in rows),
            "false_acceptance_case_ids": [r["id"] for r in rows
                                          if r["accepted"] and r["expected"] != "entailment"],
            "passed": all(v >= 10 for v in baseline["per_label_correct"].values())
            and true >= 10 and false == 0,
            "rows": rows, "production_approved": False}
