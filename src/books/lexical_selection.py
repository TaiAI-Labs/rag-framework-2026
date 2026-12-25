"""Opt-in, model-free global salience selection with exact source evidence.

The lexical relevance/novelty heuristic is not a semantic verifier. It is a
separate comparator, never a silent fallback for a failing model.
"""
from collections import Counter
import json
import math

from src.books.constrained_selection import MAX_SOURCE_IDS, MAX_SELECTED_IDS, render_selected_claims
from src.books.quarantine_validation import quarantine_request, validate_quarantined_completion
from src.core.book_intelligence import STOP, words


def rank_safe_sentences(payload):
    """Rank across the whole safe window, not fixed positional partitions."""
    data = json.loads(payload)
    rows = data["source_sentences"]
    cap = data["max_claims"]
    if (not 1 <= len(rows) <= MAX_SOURCE_IDS
            or type(cap) is not int or not 1 <= cap <= MAX_SELECTED_IDS):
        raise ValueError("Invalid lexical selection budget")
    terms = [set(words(row["text"])) - STOP for row in rows]
    title = set(words(data["chapter_title"])) - STOP
    counts = Counter(term for row in terms for term in row)
    maximum = math.log1p(len(rows))
    relevance = [
        2 * len(row & title) / max(1, len(title))
        + math.fsum(math.log1p(counts[t]) for t in sorted(row))
        / (maximum * max(1, len(row)))
        for row in terms
    ]
    selected = []
    seen = set()
    while len(selected) < cap:
        eligible = [i for i, row in enumerate(rows)
                    if i not in selected and row["text"].strip() not in seen]
        if not eligible:
            break

        def key(i):
            overlap = max((len(terms[i] & terms[j]) / max(1, len(terms[i] | terms[j]))
                           for j in selected), default=0.0)
            return (-(relevance[i] - 0.5 * overlap),
                    tuple(words(rows[i]["text"])), rows[i]["text"], rows[i]["id"])

        winner = min(eligible, key=key)
        selected.append(winner)
        seen.add(rows[winner]["text"].strip())
    return tuple(sorted(rows[i]["id"] for i in selected))


class LexicalSelection:
    """Callable candidate using caller-supplied units; no model calls."""

    def __init__(self, count_units):
        if not callable(count_units):
            raise ValueError("Trusted unit counter required")
        self.count_units = count_units
        self.last_quarantined_ids = ()

    def __call__(self, request, max_output_units):
        self.last_quarantined_ids = ()
        if not isinstance(request, str) or not 0 < len(request) <= 65536:
            raise ValueError("Invalid lexical request")
        if type(max_output_units) is not int or not 1 <= max_output_units <= 1024:
            raise ValueError("Invalid lexical output cap")
        payload, self.last_quarantined_ids = quarantine_request(request)
        raw = render_selected_claims(payload, rank_safe_sentences(payload))
        units = self.count_units(raw)
        if type(units) is not int or not 1 <= units <= max_output_units:
            raise ValueError("Rendered lexical excerpts exceed output budget")
        return validate_quarantined_completion(request, raw, self.last_quarantined_ids,
                                               reject_placeholder=True)
