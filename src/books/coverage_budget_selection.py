"""Opt-in coverage-aware repair of over-budget partitioned shortlists."""
from collections import Counter
import json
import math

from src.books.partitioned_budget_selection import PartitionedBudgetSelection
from src.core.book_intelligence import STOP, words


class CoverageBudgetSelection(PartitionedBudgetSelection):
    """Keep the fast path unchanged; prefer distinct sections during budget repair.

    Section coverage is positional, not semantic. Among feasible subsets prefer
    more sections, retained preferred excerpts, lexical centrality, then size
    and lower serialized cost. Never infer or restore quarantined text.
    """

    def _budget_objective(self, payload, preferred):
        data = json.loads(payload)
        rows = data["source_sentences"]
        n = len(rows)
        count = min(data["max_claims"], n)
        parts = {rows[i]["id"]: part for part in range(count)
                 for i in range(part*n//count, (part+1)*n//count)}
        terms = [set(words(row["text"])) - STOP for row in rows]
        counts = Counter(term for row in terms for term in row)
        title = set(words(data["chapter_title"])) - STOP
        scores = {
            row["id"]: ((math.fsum(math.log1p(counts[t]) for t in sorted(ts))
                         + 2 * len(ts & title)) / math.sqrt(len(ts))) if ts else 0.0
            for row, ts in zip(rows, terms, strict=True)
        }

        def key(ids, units):
            return (-len({parts[i] for i in ids}), -len(preferred.intersection(ids)),
                    -math.fsum(scores[i] for i in ids), -len(ids), units, ids)

        return key
