"""Opt-in budget-aware exact excerpts, not a model fallback or semantic verifier."""
from itertools import combinations
import json

from src.books.constrained_selection import MAX_SOURCE_IDS, MAX_SELECTED_IDS, render_selected_claims
from src.books.lexical_selection import rank_safe_sentences
from src.books.local_generator import quarantine_request, validate_quarantined_completion


class BudgetedLexicalSelection:
    """Choose a feasible subset of safe sentences without truncating evidence.

    Prefer coverage of the original lexical shortlist, then more excerpts.
    Enumerate at most 696 combinations; no inference, no restoration of
    quarantined source, no repair of a model completion.
    """

    def __init__(self, count_units):
        if not callable(count_units):
            raise ValueError("Trusted unit counter required")
        self.count_units = count_units
        self.last_quarantined_ids = ()

    def _rank(self, payload):
        return rank_safe_sentences(payload)

    def _budget_objective(self, payload, preferred):
        return lambda ids, units: (-len(preferred.intersection(ids)), -len(ids), units, ids)

    def __call__(self, request, max_output_units):
        self.last_quarantined_ids = ()
        if not isinstance(request, str) or not 0 < len(request) <= 65536:
            raise ValueError("Invalid lexical request")
        if type(max_output_units) is not int or not 1 <= max_output_units <= 1024:
            raise ValueError("Invalid lexical output cap")
        payload, self.last_quarantined_ids = quarantine_request(request)
        data = json.loads(payload)
        rows, cap = data["source_sentences"], data["max_claims"]
        if not 1 <= len(rows) <= MAX_SOURCE_IDS or not 1 <= cap <= MAX_SELECTED_IDS:
            raise ValueError("Invalid lexical selection budget")
        shortlist = self._rank(payload)
        preferred = set(shortlist)
        # If every preferred excerpt fits, it is already optimal for the
        # shortlist-coverage objective. Ranking has removed exact duplicates.
        raw = render_selected_claims(payload, shortlist)
        units = self.count_units(raw)
        if type(units) is not int or units < 1:
            raise ValueError("Invalid rendered unit count")
        if units <= max_output_units:
            return validate_quarantined_completion(request, raw, self.last_quarantined_ids,
                                                   reject_placeholder=True)
        texts = {row["id"]: row["text"].strip() for row in rows}
        objective = self._budget_objective(payload, preferred)
        best = None
        for size in range(1, min(cap, len(rows)) + 1):
            for ids in combinations(sorted(texts), size):
                if len({texts[i] for i in ids}) != size:
                    continue
                raw = render_selected_claims(payload, ids)
                units = self.count_units(raw)
                if type(units) is not int or units < 1:
                    raise ValueError("Invalid rendered unit count")
                if units > max_output_units:
                    continue
                key = objective(ids, units)
                if best is None or key < best[0]:
                    best = (key, raw)
        if best is None:
            raise ValueError("No complete safe excerpt fits output budget")
        return validate_quarantined_completion(request, best[1], self.last_quarantined_ids,
                                               reject_placeholder=True)
