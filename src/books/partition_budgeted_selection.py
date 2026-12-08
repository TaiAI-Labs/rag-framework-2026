"""Opt-in partition-aware ranking under the existing exact budget contract."""
from collections import Counter
import json
import math

from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.core.book_intelligence import STOP, words


class PartitionBudgetedSelection(BudgetedLexicalSelection):
    """Use the established outline's partitioned centrality on safe unique rows.

    No new semantic claim, quarantine exception, or automatic fallback.
    Preserve the parent's exact evidence, budget, and bounded subset search.
    """

    def _shortlist(self, payload):
        data = json.loads(payload)
        rows, seen = [], set()
        for row in data["source_sentences"]:
            text = row["text"].strip()
            if text not in seen:
                seen.add(text)
                rows.append(row)
        terms = [set(words(row["text"])) - STOP for row in rows]
        counts = Counter(term for row in terms for term in row)
        title = set(words(data["chapter_title"])) - STOP

        def salience(i):
            term_set = terms[i]
            if not term_set:
                return 0.0
            return (sum(math.log1p(counts[t]) for t in sorted(term_set))
                    + 2 * len(term_set & title)) / math.sqrt(len(term_set))

        n = len(rows)
        count = min(data["max_claims"], n)
        return tuple(rows[min(range(i*n//count, (i+1)*n//count),
                              key=lambda j: (-salience(j), j))]["id"] for i in range(count))
