"""Recount frozen selections locally, with optional replay using the pinned model."""
from src.books.claim_review_protocol import _digest
from src.books.compression_review import (
    OUTPUT_CAP, PAIR_BUDGET, SELECTION_CAP, _compression_metrics, _plan,
    prepare_compression_review, validate_reviews,
)
from src.books.constrained_selection import render_selected_claims
from src.books.quarantine_validation import validate_quarantined_completion
from src.books.shared_review import (
    _comparison_report, _output_count, _prepare_comparison, _require_match, _score_compression,
)
from src.core.book_intelligence import _outline, words
from src.core.book_semantic_scorer import REVISION


def _selections(row, methods):
    reports = row.get("methods") if isinstance(row, dict) else None
    if not isinstance(reports, dict) or set(reports) != set(methods):
        raise ValueError("Incomplete compression methods")
    chosen = {}
    for mode, report in reports.items():
        ids = report.get("selected_ids") if isinstance(report, dict) else None
        if (not isinstance(ids, list) or not all(isinstance(key, str) for key in ids)
                or ids != sorted(set(ids))):
            raise ValueError("Invalid saved selection IDs")
        chosen[mode] = set(ids)
    return chosen


def _check_window(window, selections, tokenizer):
    chapter, rows, request, payload, safe, spans = window
    excluded = set(range(1, len(rows) + 1)) - set(safe)
    first = {}
    for i in safe:
        first.setdefault(spans[i-1].text.strip(), i)
    unique = list(first.values())
    n = len(unique)
    cap = min(SELECTION_CAP, n)
    candidates = [spans[i-1] for i in unique]
    baseline = _outline(candidates, [words(span.text) for span in candidates], chapter["title"], cap)
    for mode, keys in selections.items():
        ids = [i for i in safe if rows[i-1]["id"] in keys]
        if len(ids) != cap or len({spans[i-1].text.strip() for i in ids}) != cap:
            raise ValueError("Saved selection violates a window cap or repeats text")
        if mode == "lexical_partition" and tuple(spans[i-1] for i in ids) != baseline:
            raise ValueError("Lexical baseline differs from replay")
        if mode == "semantic_partition" and any(
                i not in unique[p*n//cap:(p+1)*n//cap] for p, i in enumerate(ids)):
            raise ValueError("Saved selection violates a source partition")
        raw = render_selected_claims(payload, ids)
        validate_quarantined_completion(request, raw, excluded, reject_placeholder=True)
        if not 1 <= _output_count(tokenizer, raw) <= OUTPUT_CAP:
            raise ValueError("Saved selection exceeds output budget")


def _recount(entry, reviews, check, row, methods, tokenizer):
    bundle = prepare_compression_review(entry["chapters"], entry["work"])
    labels = validate_reviews(bundle, reviews)
    windows, blocked, pairs = _plan(bundle, PAIR_BUDGET)
    selections = _selections(row, methods)
    eligible = {rows[i-1]["id"] for _, rows, _, _, safe, _ in windows for i in safe}
    if any(keys - eligible for keys in selections.values()):
        raise ValueError("Unknown or quarantined selection")
    for window in windows:
        _check_window(window, selections, tokenizer)
    return _compression_metrics(bundle, reviews, windows, blocked, selections, pairs,
                                check["tokens"]["input_tokens"], labels)


def audit_shared_reviews(entries, first, second, plan, *, model_dir, source_check, review_check, comparison,
                         replay_calibration_rows=None):
    """Recount first. Only explicit calibration data requests a fresh ranking.

    The saved comparison records selected IDs and omits raw scores and full rankings.
    Matching selections cannot establish the provenance of the original run.
    """
    saved = comparison.get("compression") if isinstance(comparison, dict) else None
    if not isinstance(saved, list) or len(saved) != len(entries):
        raise ValueError("Incomplete shared comparison")
    records, source, review, hierarchy, tokenizer = _prepare_comparison(
        entries, first, second, plan, model_dir, (source_check, review_check))
    measured = []
    for entry, check, row in zip(entries, source["works"], saved, strict=True):
        reviews, _ = records[entry["work"]["work_id"]]
        measured.append(_recount(entry, reviews, check, row, plan["methods"], tokenizer))
    expected = _comparison_report(source, review, hierarchy, measured)
    _require_match(comparison, expected, "Shared comparison")

    # Keep the report free of work names, labels, excerpts and selection IDs.
    totals = {}
    for method in plan["methods"]:
        scores = [item["methods"][method] for item in measured]
        totals[method] = {
            **{key: sum(s[key] for s in scores)
               for key in ("selected", "important_hits", "other_hits", "unresolved_selected")},
            "macro_conservative_f1": sum(s["f1_conservative"] for s in scores) / len(scores),
            "works_below_lexical_hits": sum(
                s["important_hits"] < item["methods"]["lexical_partition"]["important_hits"]
                for s, item in zip(scores, measured, strict=True)),
        }
    result = {
        "schema": "shared-review-audit-v1", "comparison_digest": expected["audit_digest"],
        "counts": hierarchy["counts"], "label_totals": hierarchy["label_totals"],
        "hierarchy_gates": hierarchy["gates"], "macro_conservative_f1": hierarchy["macro_conservative_f1"],
        "declared_review_quality_gate_passed": hierarchy["declared_review_quality_gate_passed"],
        "works_excluded_by_partitions": sum(w["hierarchy_capacity"]["floors_excluded_by_partitions"]
                                             for w in review["works"]),
        "compression": totals, "semantic_rankings_replayed": False, "source_rights_verified": False,
        "real_book_provenance_verified": False, "reviewer_independence_verified": False,
        "semantic_verified": False, "production_approved": False,
    }
    if replay_calibration_rows is not None:
        replayed = _score_compression(entries, plan, records, source, model_dir, replay_calibration_rows)
        _require_match(saved, replayed, "Model replay")
        result.update(schema="shared-review-replay-v1", semantic_rankings_replayed=True,
                      selected_ids_match=True, model_revision=REVISION,
                      scored_pairs=sum(row["scored_pairs"] for row in replayed),
                      input_tokens=sum(row["input_tokens"] for row in replayed))
    return {**result, "audit_digest": _digest(result)}
