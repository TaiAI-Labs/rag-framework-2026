"""Bounded semantic and rank-fused extractive selection experiment.

Both candidates share the same scored safe sentences. No model generation,
automatic fallback, or semantic certification. Score scale is not calibrated
probability; fusion uses ranks rather than incomparable raw values.
"""
from collections import Counter
import json
import math
import time

from src.books.constrained_selection import render_selected_claims
from src.books.quarantine_validation import quarantine_request, validate_quarantined_completion
from src.core.book_intelligence import STOP, words


def semantic_pairs(data):
    """Build identical input pairs for token checks and actual scoring."""
    query = "Luận điểm chính của chương: " + data["chapter_title"]
    return [(query, row["text"]) for row in data["source_sentences"]]


def rank_candidates(payload, scores, *, include_partition=False):
    data = json.loads(payload)
    rows = data["source_sentences"]
    cap = data["max_claims"]
    if (not 1 <= len(rows) <= 16 or type(cap) is not int or not 1 <= cap <= 3
            or len(scores) != len(rows)
            or any(type(s) not in (int, float) or not math.isfinite(s) for s in scores)):
        raise ValueError("Invalid salience score coverage or budget")
    terms = [set(words(row["text"])) - STOP for row in rows]
    title = set(words(data["chapter_title"])) - STOP
    counts = Counter(term for row in terms for term in row)

    def tie(i):
        return (tuple(words(rows[i]["text"])), rows[i]["text"], rows[i]["id"])

    semantic = sorted(range(len(rows)), key=lambda i: (-scores[i], tie(i)))
    lexical = sorted(range(len(rows)), key=lambda i: (
        -(2 * len(terms[i] & title) + math.fsum(math.log1p(counts[t])
                                              for t in sorted(terms[i])))
        / math.sqrt(max(1, len(terms[i]))), tie(i)))
    sr = {i: n for n, i in enumerate(semantic, 1)}
    lr = {i: n for n, i in enumerate(lexical, 1)}
    # Fixed equal rank weights; not fitted on benchmark labels.
    fused = sorted(range(len(rows)), key=lambda i: (
        -(1 / (60 + sr[i]) + 1 / (60 + lr[i])), tie(i)))

    def select(order):
        chosen, seen = [], set()
        for i in order:
            text = rows[i]["text"].strip()
            if text in seen:
                continue
            chosen.append(rows[i]["id"])
            seen.add(text)
            if len(chosen) == cap:
                break
        return tuple(sorted(chosen))

    result = {"semantic_global": select(semantic), "hybrid_rrf": select(fused)}
    if include_partition:
        # Use the same unique safe-source sequence as the lexical partition
        # baseline. Keep the first occurrence; ties favor source order.
        unique, seen = [], set()
        for i, row in enumerate(rows):
            value = row["text"].strip()
            if value not in seen:
                unique.append(i)
                seen.add(value)
        n = len(unique)
        count = min(cap, n)
        chosen = []
        for part in range(count):
            section = unique[part*n//count:(part+1)*n//count]
            chosen.append(min(section, key=lambda i: (-scores[i], i)))
        result["semantic_partition"] = tuple(sorted(rows[i]["id"] for i in chosen))
    return result


class SemanticSelectionComparison:
    """Single scorer call per bounded window; shared aggregate accounting."""

    def __init__(self, scorer, count_units, *, pair_budget=48, token_budget=32768,
                 timeout_ms=120000):
        for value, maximum in ((pair_budget, 512), (token_budget, 65536),
                               (timeout_ms, 120000)):
            if type(value) is not int or not 1 <= value <= maximum:
                raise ValueError("Invalid semantic selection budget")
        if not callable(scorer) or not callable(count_units):
            raise ValueError("Trusted scorer and unit counter required")
        self.scorer, self.count_units = scorer, count_units
        self.pair_budget, self.token_budget = pair_budget, token_budget
        self.deadline = time.monotonic_ns() + timeout_ms * 1_000_000
        self.pairs = self.tokens = 0
        self.last_quarantined_ids = ()

    def compare(self, request, output_limit, *, include_partition=False):
        self.last_quarantined_ids = ()
        if not isinstance(request, str) or not 0 < len(request) <= 65536:
            raise ValueError("Invalid semantic selection request")
        if type(output_limit) is not int or not 1 <= output_limit <= 1024:
            raise ValueError("Invalid semantic selection output budget")
        payload, self.last_quarantined_ids = quarantine_request(request)
        data = json.loads(payload)
        rows = data["source_sentences"]
        n = len(rows)
        remaining = self.token_budget - self.tokens
        if (not 1 <= n <= 16 or not 1 <= data["max_claims"] <= 3
                or self.pairs + n > self.pair_budget or remaining < n):
            raise ValueError("Semantic selection aggregate budget exceeded")
        if time.monotonic_ns() >= self.deadline:
            raise TimeoutError("Semantic selection deadline exceeded")
        self.pairs += n
        scores, charged = self.scorer(semantic_pairs(data), remaining, self.deadline)
        if type(charged) is not int or not n <= charged <= remaining:
            raise ValueError("Invalid semantic selection token accounting")
        self.tokens += charged
        if time.monotonic_ns() >= self.deadline:
            raise TimeoutError("Semantic selection deadline exceeded")
        results = {}
        for key, ids in rank_candidates(payload, scores, include_partition=include_partition).items():
            raw = render_selected_claims(payload, ids)
            units = self.count_units(raw)
            if type(units) is not int or not 1 <= units <= output_limit:
                raise ValueError("Semantic selection rendered output exceeds budget")
            results[key] = validate_quarantined_completion(
                request, raw, self.last_quarantined_ids, reject_placeholder=True)
        return results
