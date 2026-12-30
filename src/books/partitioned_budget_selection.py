"""Opt-in section-aware ranking of already quarantined exact excerpts."""
from collections import Counter
import json
import math

from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.books.constrained_selection import MAX_SELECTED_IDS, MAX_SOURCE_IDS
from src.core.book_intelligence import STOP, words


def rank_partitioned_sentences(payload):
    data = json.loads(payload)
    rows, cap = data["source_sentences"], data["max_claims"]
    if not 1 <= len(rows) <= MAX_SOURCE_IDS or type(cap) is not int or not 1 <= cap <= MAX_SELECTED_IDS:
        raise ValueError("Invalid section selection budget")
    terms = [set(words(row["text"])) - STOP for row in rows]
    counts = Counter(term for row in terms for term in row)
    title = set(words(data["chapter_title"])) - STOP

    def rank(i):
        row = terms[i]
        score = ((math.fsum(math.log1p(counts[t]) for t in sorted(row))
                  + 2 * len(row & title)) / math.sqrt(len(row))) if row else 0.0
        return -score, i

    selected, seen = [], set()
    n = len(rows)
    count = min(cap, n)

    def take(indices):
        available = [i for i in indices if rows[i]["text"].strip() not in seen]
        if available:
            winner = min(available, key=rank)
            selected.append(rows[winner]["id"])
            seen.add(rows[winner]["text"].strip())

    for part in range(count):
        take(range(part * n // count, (part + 1) * n // count))
    while len(selected) < count:
        before = len(selected)
        take(range(n))
        if len(selected) == before:
            break
    return tuple(sorted(selected))


class PartitionedBudgetSelection(BudgetedLexicalSelection):
    def _rank(self, payload):
        return rank_partitioned_sentences(payload)
