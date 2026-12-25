"""Private, source-bound windowed salience comparison for H and I.

Authored benchmark success is not independent book quality. The operator
must verify source rights and reviewer independence outside this protocol.
Labels are never supplied to the model. All outputs remain experimental.
"""
import json

from src.books.abstractive import _parse
from src.books.claim_review_protocol import _digest
from src.books.constrained_selection import render_selected_claims
from src.books.quarantine_validation import quarantine_request, validate_quarantined_completion
from src.books.review_protocol import prepare_review, _labels, _reviewer_identity
from src.books.semantic_selection import SemanticSelectionComparison
from src.core.book_intelligence import Excerpt, _outline, words


WINDOW_SENTENCES = 16
SELECTION_CAP = 3
OUTPUT_CAP = 1024
PAIR_BUDGET = 512
TOKEN_BUDGET = 65536


def prepare_compression_review(chapters, work):
    source = prepare_review(chapters, work)
    payload = {"schema": "book-compression-review-v1", "source": source,
               "window_sentences": WINDOW_SENTENCES, "selection_cap": SELECTION_CAP,
               "output_cap": OUTPUT_CAP, "selection_budget": "equal_unique_sentence_cap"}
    return {**payload, "digest": _digest(payload)}


def compression_reviewer_template(chapters, work, reviewer_id):
    """Blank, source-bound labels; no predictions or source text in template."""
    _reviewer_identity(reviewer_id)
    bundle = prepare_compression_review(chapters, work)
    return {"reviewer_id": reviewer_id, "bundle_digest": bundle["digest"],
            "labels": {s["id"]: "" for c in bundle["source"]["chapters"]
                       for s in c["sentences"]}}


def validate_reviews(bundle, reviews):
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Exactly two compression reviews required")
    ids = {s["id"] for c in bundle["source"]["chapters"] for s in c["sentences"]}
    r1, a = _labels(reviews[0], bundle, ids)
    r2, b = _labels(reviews[1], bundle, ids)
    if r1 == r2:
        raise ValueError("Distinct reviewer declarations required")
    important = {key for key in ids if a[key] == b[key] == "important"}
    other = {key for key in ids if a[key] == b[key] == "other"}
    if not important or not other:
        raise ValueError("Review requires agreed important and other sentences")
    return important, other, ids - important - other


def _plan(bundle, pair_budget):
    """Preflight the entire bounded source before the first scoring dispatch."""
    windows = []
    blocked = set()
    total = 0
    for c in bundle["source"]["chapters"]:
        sentences = c["sentences"]
        for offset in range(0, len(sentences), WINDOW_SENTENCES):
            rows = sentences[offset:offset+WINDOW_SENTENCES]
            start, end = rows[0]["start"], rows[-1]["end"]
            request = json.dumps({"max_claims": SELECTION_CAP, "source_data": {
                "chapter_title": c["title"], "text": c["text"][start:end],
                "sentences": [{"id": i, "start": s["start"]-start, "end": s["end"]-start}
                              for i, s in enumerate(rows, 1)]}}, ensure_ascii=False)
            if len(request) > 65536:
                raise ValueError("Compression review request exceeds character budget")
            # All-quarantined windows or flagged titles fail closed. Do not
            # skip source, restore it, or run a model on an incomplete plan.
            payload, excluded = quarantine_request(request)
            blocked.update(rows[i-1]["id"] for i in excluded)
            safe_ids = [i for i in range(1, len(rows)+1) if i not in excluded]
            total += len(safe_ids)
            if total > pair_budget:
                raise ValueError("Compression review pair budget exceeded before scoring")
            # Every eligible occurrence can be selected. Check it separately
            # so repeated source text remains valid across distinct IDs.
            for i in safe_ids:
                literal = render_selected_claims(payload, [i])
                try:
                    validate_quarantined_completion(request, literal, excluded, reject_placeholder=True)
                except ValueError as exc:
                    raise ValueError(f"Invalid literal excerpt at {rows[i-1]['id']}") from exc
            spans = tuple(Excerpt(c["key"], c["sha256"], s["start"], s["end"], s["text"])
                          for s in rows)
            windows.append((c, rows, request, payload, safe_ids, spans))
    return windows, blocked, total


def _selection_capacity(windows, important):
    """Optimistic hit ceilings under safe-source, uniqueness and count caps.

    Global methods may choose any occurrence in a duplicate group. Partition
    methods use the first safe occurrence, then one per equal-count partition.
    Neither ceiling accounts for rendered token budgets or actual ranking.
    This is post-label diagnostic accounting only, never a selector input.
    """
    selected_cap = global_hits = partition_hits = 0
    for _, rows, _, _, safe_ids, spans in windows:
        groups = {}
        for i in safe_ids:
            groups.setdefault(spans[i-1].text.strip(), []).append(rows[i-1]["id"])
        n = len(groups)
        cap = min(SELECTION_CAP, n)
        selected_cap += cap
        global_hits += min(cap, sum(any(key in important for key in group)
                                    for group in groups.values()))
        first = [group[0] for group in groups.values()]
        for part in range(cap):
            partition_hits += int(any(key in important for key in
                                      first[part*n//cap:(part+1)*n//cap]))
    return {"selected_cap": selected_cap,
            "global_important_hit_upper_bound": global_hits,
            "partition_important_hit_upper_bound": partition_hits,
            "global_recall_upper_bound": global_hits / len(important),
            "partition_recall_upper_bound": partition_hits / len(important),
            "ignores_output_token_budget": True}


def preflight_compression_reviews(chapters, work, reviews):
    """Verify completed labels and bounded source plan before model loading."""
    bundle = prepare_compression_review(chapters, work)
    important, other, unresolved = validate_reviews(bundle, reviews)
    windows, blocked, pairs = _plan(bundle, PAIR_BUDGET)
    return {"schema": "book-compression-preflight-v1",
            "bundle_digest": bundle["digest"],
            "review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": reviews}),
            "window_count": len(windows), "planned_pairs": pairs,
            "selection_capacity": _selection_capacity(windows, important),
            "agreed_important": len(important), "agreed_other": len(other),
            "unresolved": len(unresolved),
            "resolved_fraction": (len(important) + len(other)) /
                                 (len(important) + len(other) + len(unresolved)),
            "quarantined_count": len(blocked),
            "quarantined_important_count": len(blocked & important),
            "reviewer_independence_verified": False, "semantic_verified": False,
            "production_approved": False}


def compare_reviewed_compression(chapters, work, reviews, scorer, count_units,
                                 *, pair_budget=PAIR_BUDGET, token_budget=TOKEN_BUDGET, timeout_ms=120000,
                                 include_partition=False):
    """Compare H, I and lexical at equal safe-source excerpt caps.

    Recall denominator includes quarantined important sentences. Unresolved
    labels are reported, never treated as negatives. No review label changes
    selection, no fallback or silent truncation. Failures return no report.
    """
    bundle = prepare_compression_review(chapters, work)
    labels = validate_reviews(bundle, reviews)
    engine = SemanticSelectionComparison(scorer, count_units, pair_budget=pair_budget,
                                         token_budget=token_budget, timeout_ms=timeout_ms)
    windows, blocked, planned_pairs = _plan(bundle, pair_budget)
    selected = {mode: set() for mode in ("semantic_global", "hybrid_rrf", "lexical_partition")}
    if include_partition:
        selected["semantic_partition"] = set()
    for c, rows, request, payload, safe_ids, spans in windows:
        # Match H/I's unique-text cap. Use the same safe source for lexical.
        unique = []
        seen = set()
        for i in safe_ids:
            text = spans[i-1].text.strip()
            if text not in seen:
                unique.append(i)
                seen.add(text)
        safe_spans = [spans[i-1] for i in unique]
        outline = _outline(safe_spans, [words(e.text) for e in safe_spans],
                           c["title"], min(SELECTION_CAP, len(safe_spans)))
        index = {e: i for i, e in enumerate(spans, 1)}
        lexical = render_selected_claims(payload, tuple(index[e] for e in outline))
        units = count_units(lexical)
        if type(units) is not int or not 1 <= units <= OUTPUT_CAP:
            raise ValueError("Lexical comparison output exceeds budget")
        # Validate with original local offsets and unchanged quarantine rules.
        validate_quarantined_completion(request, lexical,
                                        tuple(i for i in index.values() if i not in safe_ids),
                                        reject_placeholder=True)
        outputs = engine.compare(request, OUTPUT_CAP, include_partition=include_partition)
        outputs["lexical_partition"] = lexical
        for mode, raw in outputs.items():
            claims = _parse(raw, spans, SELECTION_CAP)
            if len(claims) != min(SELECTION_CAP, len(unique)):
                raise ValueError("Unequal selection cap")
            for claim in claims:
                if len(claim.evidence) != 1 or claim.text != claim.evidence[0].text:
                    raise ValueError("Nonliteral reviewed selection")
                i = index[claim.evidence[0]]
                key = rows[i-1]["id"]
                if i not in safe_ids or key in selected[mode]:
                    raise ValueError("Invalid or duplicate reviewed selection")
                selected[mode].add(key)
    if engine.pairs != planned_pairs:
        raise RuntimeError("Incomplete reviewed scoring coverage")
    return _compression_metrics(bundle, reviews, windows, blocked, selected, engine.pairs, engine.tokens, labels)


def _compression_metrics(bundle, reviews, windows, blocked, selected, pairs, tokens, labels):
    """Compute the same quantities for live comparison and saved-selection replay."""
    important, other, unresolved = labels

    def metrics(keys):
        hits, misses = len(keys & important), len(keys & other)
        precision = hits / len(keys) if keys else 0.0
        recall = hits / len(important)
        return {"selected": len(keys), "important_hits": hits, "other_hits": misses,
                "unresolved_selected": len(keys & unresolved),
                "recall": recall,
                "precision_resolved": hits/(hits+misses) if hits+misses else None,
                "precision_conservative": precision,
                "f1_conservative": (2 * precision * recall / (precision + recall)
                                    if precision + recall else 0.0),
                "selected_ids": sorted(keys), "missed_important_ids": sorted(important-keys)}

    return {"schema": "book-compression-review-metrics-v1",
            "bundle_digest": bundle["digest"],
            "review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": reviews}),
            "work_id": bundle["source"]["work"]["work_id"], "window_count": len(windows),
            "scored_pairs": pairs, "input_tokens": tokens,
            "selection_capacity": _selection_capacity(windows, important),
            "agreed_important": len(important), "agreed_other": len(other),
            "unresolved": len(unresolved), "quarantined_ids": sorted(blocked),
            "quarantined_important_ids": sorted(blocked & important),
            "methods": {mode: metrics(keys) for mode, keys in selected.items()},
            "reviewer_independence_verified": False, "semantic_verified": False,
            "production_approved": False}
