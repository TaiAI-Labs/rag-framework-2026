"""Experimental clause-local NLI comparison, never a live evidence verifier.

Clause scores can lose conditions, quantifiers, and cross-sentence context.
Keep the full-premise baseline and its release gate unchanged. Do not treat
strongest-clause relevance or consensus as proof of entailment.
"""
import re

from src.core.nli_evidence_pilot import MIN_MARGIN, decide, evaluate


BOUNDARY = re.compile(r"(?<=[.!?;])\s+")
MAX_CLAUSES = 4
MAX_EXTRA_PAIRS = 144


def plan_clause_views(cases):
    """Preflight bounded literal clause views; no hypothesis-dependent selection."""
    plans = []
    extra = 0
    for case in cases:
        premise, hypothesis = case["premise"], case["hypothesis"]
        if (not isinstance(premise, str) or not premise.strip()
                or not isinstance(hypothesis, str) or not hypothesis.strip()
                or len(premise) > 16000 or len(hypothesis) > 4000):
            raise ValueError("Invalid clause diagnostic text")
        clauses = tuple(part.strip() for part in BOUNDARY.split(premise.strip()) if part.strip())
        if not 1 <= len(clauses) <= MAX_CLAUSES:
            raise ValueError("Clause diagnostic view limit exceeded")
        if len(clauses) > 1:
            extra += len(clauses)
        if extra > MAX_EXTRA_PAIRS:
            raise ValueError("Clause diagnostic pair budget exceeded")
        plans.append(clauses)
    return tuple(plans), extra


def compare_views(cases, full_predictions, clause_predictions):
    """Compare raw observed logits without manufacturing or repairing scores.

    Experimental clause candidate: select the strongest decisive local view
    when all decisive local views agree; otherwise retain the full logits.
    Separate conservative consensus only accepts a baseline entailment with a
    local entailment witness and no decisive local contradiction. No threshold
    tuning. Both use the original 0.5 margin, and neither is promoted.
    """
    plans, expected_extra = plan_clause_views(cases)
    if not len(cases) == len(full_predictions) == len(clause_predictions):
        raise ValueError("Incomplete clause diagnostic")
    baseline = evaluate(cases, full_predictions)
    chosen, details = [], []
    accepted_true = accepted_false = observed_extra = 0
    false_ids, conflict_accept_ids = [], []
    for case, clauses, full, local in zip(cases, plans, full_predictions, clause_predictions, strict=True):
        full_label, full_accepted, _ = decide(full)
        if len(clauses) == 1:
            if local:
                raise ValueError("Unexpected single-clause scoring")
            observed = [full]
        else:
            if len(local) != len(clauses):
                raise ValueError("Incomplete clause score coverage")
            observed_extra += len(local)
            observed = local
        decisions = [decide(row) for row in observed]
        decisive = [(i, label, margin) for i, (label, _, margin) in enumerate(decisions)
                    if label != "neutral" and margin >= MIN_MARGIN]
        labels = {label for _, label, _ in decisive}
        conflict = len(labels) > 1
        index = None
        if len(labels) == 1:
            index = min(decisive, key=lambda item: (-item[2], item[0]))[0]
        logits = full if index is None else observed[index]
        chosen.append(logits)
        candidate_label, candidate_accepted, _ = decide(logits)
        if conflict and candidate_accepted:
            conflict_accept_ids.append(case["id"])
        consensus = full_accepted and labels == {"entailment"}
        accepted_true += consensus and case["label"] == "entailment"
        accepted_false += consensus and case["label"] != "entailment"
        if consensus and case["label"] != "entailment":
            false_ids.append(case["id"])
        details.append({"id": case["id"], "full_label": full_label,
                        "clause_count": len(clauses),
                        "clause_labels": [label for label, _, _ in decisions],
                        "decisive_conflict": conflict,
                        "chosen_clause_index": None if index is None else index + 1,
                        "candidate_label": candidate_label,
                        "candidate_accepted": candidate_accepted,
                        "consensus_accepted": consensus})
    if observed_extra != expected_extra:
        raise RuntimeError("Incomplete clause pair accounting")
    candidate = evaluate(cases, chosen)
    candidate["accepted_conflicting_clause_ids"] = conflict_accept_ids
    candidate["passed"] = candidate["passed"] and not conflict_accept_ids
    consensus = {"classification_unchanged": True,
                 "per_label_correct": baseline["per_label_correct"],
                 "accepted_entailment": accepted_true, "false_entailment": accepted_false,
                 "false_acceptance_case_ids": false_ids,
                 "passed": (all(v >= 10 for v in baseline["per_label_correct"].values())
                            and accepted_true >= 10 and accepted_false == 0)}
    return {"scope": "authored_clause_nli_diagnostic", "complete": True,
            "extra_scored_pairs": observed_extra, "strongest_clause": candidate,
            "conservative_consensus": consensus, "rows": details,
            "production_approved": False}
