"""Private, bounded real-excerpt evaluation of semantic candidate H.

The reviewers' labels are never model input. Their identity, source rights and
independence remain operator declarations, not verified facts.
"""
import json

from src.books.abstractive import _parse
from src.books.local_generator import quarantine_request
from src.books.review_protocol import _labels, prepare_review
from src.books.semantic_selection import SemanticSelectionComparison
from src.core.book_intelligence import _outline, _spans, digest, words


def evaluate_semantic_salience(chapters, work, reviews, scorer, count_units):
    """Compare H and lexical partitioning on identical safe source and caps.

    Freeze at most 16 preselected excerpts, each 4–16 original sentences.
    Original quarantined and unresolved labels remain visible in the metrics.
    No automatic restoration, retries, fallback, or production approval.
    """
    bundle = prepare_review(chapters, work)
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Exactly two reviews required")
    all_ids = {s["id"] for c in bundle["chapters"] for s in c["sentences"]}
    ra, a = _labels(reviews[0], bundle, all_ids)
    rb, b = _labels(reviews[1], bundle, all_ids)
    if ra == rb:
        raise ValueError("Distinct reviewer declarations required")
    important = {k for k in all_ids if a[k] == b[k] == "important"}
    other = {k for k in all_ids if a[k] == b[k] == "other"}
    resolved = important | other
    if not important or not other:
        raise ValueError("Review requires agreed important and other sentences")
    if any(not 4 <= len(c["sentences"]) <= 16 for c in bundle["chapters"]):
        raise ValueError("Each frozen excerpt must have 4–16 sentences")
    # Preflight every window before spending model compute.
    prepared = []
    for chapter, record in zip(chapters, bundle["chapters"]):
        spans = _spans(chapter, digest(chapter.text))
        request = json.dumps({"max_claims": 3, "source_data": {
            "chapter_title": chapter.title, "text": chapter.text,
            "sentences": [{"id": n, "start": e.start, "end": e.end}
                          for n, e in enumerate(spans, 1)]}}, ensure_ascii=False)
        if len(request) > 65536:
            raise ValueError("Excerpt request exceeds character budget")
        _, blocked = quarantine_request(request)
        safe = tuple(e for n, e in enumerate(spans, 1) if n not in blocked)
        if len(safe) < 3:
            raise ValueError("Fewer than three safe sentences require review")
        prepared.append((chapter, record, spans, request, blocked, safe))
    engine = SemanticSelectionComparison(scorer, count_units, pair_budget=256,
                                         token_budget=65536, timeout_ms=120000)
    chosen = {"semantic_global": set(), "lexical": set()}
    blocked_ids = set()
    rows = []

    def metrics(selected, universe):
        gold = important & universe
        negatives = other & universe
        tp = len(selected & gold)
        fp = len(selected & negatives)
        return {"selected": len(selected), "true_positive": tp, "false_positive": fp,
                "false_negative": len(gold) - tp,
                "unresolved_selected": len(selected - resolved),
                "precision_resolved": tp / (tp + fp) if tp + fp else None,
                "recall_resolved": tp / len(gold) if gold else None}

    for chapter, record, spans, request, blocked, safe in prepared:
        lookup = {e: s["id"] for e, s in zip(spans, record["sentences"])}
        universe = set(lookup.values())
        excluded = {lookup[spans[n-1]] for n in blocked}
        blocked_ids.update(excluded)
        # Use original safe excerpts, not rewritten or resegmented text.
        baseline = _outline(safe, [words(e.text) for e in safe], chapter.title, 3)
        outputs = engine.compare(request, 256)
        if engine.last_quarantined_ids != blocked:
            raise ValueError("Quarantine decision mismatch")
        claims = _parse(outputs["semantic_global"], spans, 3)
        if any(len(c.evidence) != 1 or c.text != c.evidence[0].text for c in claims):
            raise ValueError("Nonliteral semantic prediction")
        predictions = {"semantic_global": tuple(c.evidence[0] for c in claims),
                       "lexical": baseline}
        row = {"chapter_key": chapter.key, "quarantined": sorted(excluded),
               "agreed_important": len(important & universe)}
        for mode, excerpts in predictions.items():
            ids = {lookup[e] for e in excerpts}
            if not 1 <= len(ids) <= 3 or len(ids) != len(excerpts) or ids & excluded:
                raise ValueError("Invalid or quarantined prediction")
            chosen[mode].update(ids)
            row[mode] = {**metrics(ids, universe), "selected_ids": sorted(ids)}
        rows.append(row)

    result = {mode: metrics(ids, all_ids) for mode, ids in chosen.items()}
    # Keep impossible budgets and quarantine losses in the denominator.
    upper_hits = sum(min(3, len((important & {s["id"] for s in c["sentences"]})
                                - blocked_ids)) for c in bundle["chapters"])
    h, lexical = result["semantic_global"], result["lexical"]
    checks = {"recall_at_least_90_percent": h["recall_resolved"] >= .9,
              "not_below_lexical_hits": h["true_positive"] >= lexical["true_positive"],
              "not_above_lexical_false_positives": h["false_positive"] <= lexical["false_positive"],
              "no_unresolved_selected": h["unresolved_selected"] == 0,
              "resolved_fraction_at_least_90_percent": len(resolved) / len(all_ids) >= .9}
    return {"schema": "semantic-salience-review-v1", "bundle_digest": bundle["digest"],
            "work_id": work["work_id"], "sentences": len(all_ids),
            "agreed_important": len(important), "agreed_other": len(other),
            "unresolved": len(all_ids - resolved), "sections_per_excerpt": 3,
            "quarantined_important": len(important & blocked_ids),
            "recall_upper_bound": upper_hits / len(important),
            "scored_pairs": engine.pairs, "input_tokens": engine.tokens,
            **result, "rows": rows, "acceptance_checks": checks,
            "candidate_metrics_passed": all(checks.values()),
            "reviewer_independence_verified": False, "source_rights_verified": False,
            "semantic_verified": False, "production_approved": False}
