"""Lexical relevance clause selection diagnostic; no live NLI policy."""
import re
import unicodedata

from src.core.nli_clause_diagnostic import plan_clause_views
from src.core.nli_evidence_pilot import evaluate


def _tokens(text):
    return set(re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text).casefold()))


def compare_relevance_views(cases, full_predictions, clause_predictions):
    """Select a unique best lexical-overlap clause, otherwise keep full premise.

    Uses existing observed logits, never gold labels to choose a clause.
    Lexical similarity cannot establish entailment or preserve all context.
    """
    plans, extra = plan_clause_views(cases)
    baseline = evaluate(cases, full_predictions)
    if len(clause_predictions) != len(cases):
        raise ValueError("Incomplete relevance diagnostic")
    chosen, rows = [], []
    observed = 0
    for case, clauses, full, local in zip(cases, plans, full_predictions,
                                          clause_predictions, strict=True):
        expected = len(clauses) if len(clauses) > 1 else 0
        if len(local) != expected:
            raise ValueError("Incomplete relevance clause coverage")
        observed += len(local)
        hypothesis = _tokens(case["hypothesis"])
        scores = [len(hypothesis & _tokens(clause)) for clause in clauses]
        best = max(scores)
        index = (scores.index(best) if expected and best > 0
                 and scores.count(best) == 1 else None)
        chosen.append(full if index is None else local[index])
        rows.append({"id": case["id"], "overlap_counts": scores,
                     "selected_clause": None if index is None else index + 1})
    if observed != extra:
        raise ValueError("Incomplete relevance pair accounting")
    candidate = evaluate(cases, chosen)
    return {"scope": "authored_lexical_relevance_diagnostic",
            "complete": True, "extra_model_calls": 0,
            "baseline_correct": baseline["correct"], "candidate": candidate,
            "selection_rows": rows, "production_approved": False}
