"""Experimental NLI evidence localization. Not production verification.

Keep full-context NLI as a necessary condition; require corroboration by a
literal source segment and abstain on confident segment contradiction.
This is a conservative acceptance filter, not a new classifier.
"""
import math
import re

from src.core.nli_evidence_pilot import LABELS, MIN_MARGIN, decide


def segments(premise):
    if not isinstance(premise, str) or not 0 < len(premise) <= 4096:
        raise ValueError("Invalid localized premise")
    # Preserve punctuation and original wording; never split within decimals.
    rows = tuple(s.strip() for s in re.split(r"(?<=[.!?;])\s+", premise.strip()) if s.strip())
    if not 1 <= len(rows) <= 8:
        raise ValueError("Localized segment budget exceeded")
    return rows


def localized_decision(full_logits, segment_logits, *, min_margin=MIN_MARGIN):
    if (type(min_margin) not in (int, float) or not math.isfinite(min_margin)
            or min_margin < MIN_MARGIN or not 1 <= len(segment_logits) <= 8):
        raise ValueError("Invalid localized decision budget")
    label, full_accepted, margin = decide(full_logits, min_margin)
    decisions = [decide(row, min_margin) for row in segment_logits]
    support = [i for i, (_, accepted, _) in enumerate(decisions, 1) if accepted]
    veto = [i for i, (name, _, confidence) in enumerate(decisions, 1)
            if name == "contradiction" and confidence >= min_margin]
    return {"predicted": label, "full_accepted": full_accepted, "margin": margin,
            "accepted": full_accepted and bool(support) and not veto,
            "support_segments": support, "contradiction_segments": veto}


def compare_localized(cases, full_scores, scorer, *, minimum, pair_budget=256):
    """Run only bounded localized calls; labels never enter scoring.

    Report original classification and both acceptance policies separately.
    No retry, selection fallback, threshold fitting or label override.
    """
    if (not isinstance(cases, (list, tuple)) or not 1 <= len(cases) <= 36
            or len(full_scores) != len(cases) or not callable(scorer)
            or type(minimum) is not int or minimum < 1
            or type(pair_budget) is not int or not 1 <= pair_budget <= 256):
        raise ValueError("Invalid localized evaluation")
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate localized evaluation ID")
    counts = {label: sum(c["label"] == label for c in cases) for label in LABELS}
    if sum(counts.values()) != len(cases) or any(n < minimum for n in counts.values()):
        raise ValueError("Incomplete localized label coverage")
    planned = [segments(c["premise"]) for c in cases]
    additional = sum(len(s) for s, c in zip(planned, cases) if s != (c["premise"],))
    if additional > pair_budget:
        raise ValueError("Localized pair budget exceeded before scoring")
    correct = dict.fromkeys(LABELS, 0)
    base_true = base_false = accepted_true = accepted_false = 0
    rows = []
    calls = 0
    for case, parts, full in zip(cases, planned, full_scores):
        if parts == (case["premise"],):
            scores = [full]
        else:
            scores = []
            for part in parts:
                scores.append(scorer(part, case["hypothesis"]))
                calls += 1
        row = localized_decision(full, scores)
        gold = case["label"]
        positive = gold == "entailment"
        correct[gold] += row["predicted"] == gold
        base_true += row["full_accepted"] and positive
        base_false += row["full_accepted"] and not positive
        accepted_true += row["accepted"] and positive
        accepted_false += row["accepted"] and not positive
        rows.append({"id": case["id"], "expected": gold, "segment_count": len(parts), **row})
    if calls != additional:
        raise RuntimeError("Localized scoring accounting mismatch")
    checks = {"per_label_minimum": all(n >= minimum for n in correct.values()),
              "accepted_entailment_minimum": accepted_true >= minimum,
              "false_entailment_zero": accepted_false == 0}
    return {"scope": "localized_acceptance_filter", "complete": True,
            "minimum_per_label": minimum, "per_label_correct": correct,
            "full_context": {"accepted_entailment": base_true, "false_entailment": base_false},
            "localized": {"accepted_entailment": accepted_true, "false_entailment": accepted_false},
            "additional_scored_pairs": calls,
            "checks": checks, "passed": all(checks.values()), "rows": rows,
            "semantic_verified": False, "production_approved": False}
