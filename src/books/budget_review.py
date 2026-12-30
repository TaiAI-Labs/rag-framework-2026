"""Private two-reviewer comparison of bounded exact excerpt selectors.

The labels are never passed to a selector. Provenance, rights, independence
and counter identity are operator declarations, not authenticated facts.
"""
from src.books.abstractive import _parse, _units
from src.books.budgeted_lexical_selection import BudgetedLexicalSelection
from src.books.claim_review_protocol import _digest
from src.books.compression_review import _plan, validate_reviews, SELECTION_CAP, WINDOW_SENTENCES
from src.books.partitioned_budget_selection import PartitionedBudgetSelection
from src.books.review_protocol import prepare_review

CAPS = (64, 128, 256)
METHODS = (("budgeted_v2", BudgetedLexicalSelection),
           ("section_aware_v1", PartitionedBudgetSelection))


def prepare_budget_review(chapters, work, *, unit_id="utf8-bytes-v1"):
    if (not isinstance(unit_id, str) or not unit_id.strip()
            or len(unit_id) > 128 or unit_id != unit_id.strip()):
        raise ValueError("Invalid declared unit identity")
    payload = {"schema": "book-budget-review-v1", "source": prepare_review(chapters, work),
               "unit_id": unit_id, "caps": list(CAPS),
               "window_sentences": WINDOW_SENTENCES, "selection_cap": SELECTION_CAP,
               "methods": [name for name, _ in METHODS]}
    return {**payload, "digest": _digest(payload)}


def compare_budget_review(chapters, work, reviews, count_units, *, unit_id="utf8-bytes-v1"):
    bundle = prepare_budget_review(chapters, work, unit_id=unit_id)
    important, other, unresolved = validate_reviews(bundle, reviews)
    if not callable(count_units):
        raise ValueError("Trusted unit counter required")
    # Preflight all windows before selection; no partial source plan.
    windows, blocked, _ = _plan(bundle, 512)
    results = []
    for cap in CAPS:
        for name, factory in METHODS:
            selected, abstained = set(), []
            total_units = valid = 0
            selector = factory(count_units)
            for c, rows, request, _, safe_ids, spans in windows:
                try:
                    raw = selector(request, cap)
                except ValueError as exc:
                    # Only the explicit no-feasible-excerpt outcome is an
                    # abstention. All other validation errors abort the report.
                    if str(exc) != "No complete safe excerpt fits output budget":
                        raise
                    abstained.append(rows[0]["id"])
                    continue
                units = _units(count_units, raw)
                if units > cap:
                    raise ValueError("Reviewed selection exceeds output budget")
                claims = _parse(raw, spans, SELECTION_CAP)
                index = {span: i for i, span in enumerate(spans, 1)}
                for claim in claims:
                    if len(claim.evidence) != 1 or claim.text != claim.evidence[0].text:
                        raise ValueError("Nonliteral reviewed budget selection")
                    i = index[claim.evidence[0]]
                    key = rows[i-1]["id"]
                    if i not in safe_ids or key in selected:
                        raise ValueError("Invalid or duplicate reviewed budget selection")
                    selected.add(key)
                total_units += units
                valid += 1
            hits = len(selected & important)
            results.append({"method": name, "cap": cap, "valid_windows": valid,
                            "abstained_windows": abstained, "output_units": total_units,
                            "selected": len(selected), "important_hits": hits,
                            "other_hits": len(selected & other),
                            "unresolved_selected": len(selected & unresolved),
                            "recall": hits / len(important),
                            "precision_conservative": hits / len(selected) if selected else 0.0,
                            "selected_ids": sorted(selected),
                            "missed_important_ids": sorted(important - selected)})
    return {"schema": "book-budget-review-metrics-v1", "bundle_digest": bundle["digest"],
            "review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": reviews}),
            "unit_id": unit_id, "work_id": work["work_id"], "window_count": len(windows),
            "agreed_important": len(important), "agreed_other": len(other),
            "unresolved": len(unresolved), "quarantined_ids": sorted(blocked),
            "quarantined_important_ids": sorted(blocked & important), "results": results,
            "reviewer_independence_verified": False, "source_rights_verified": False,
            "counter_identity_verified": False, "semantic_verified": False,
            "production_approved": False}
