"""Local checks for one frozen hierarchy and compression review."""
from itertools import combinations
import json

from src.books.claim_review_protocol import _digest
from src.books.compression_review import (
    OUTPUT_CAP, PAIR_BUDGET, SELECTION_CAP, TOKEN_BUDGET, _plan, compare_reviewed_compression,
    prepare_compression_review,
)
from src.books.constrained_selection import render_selected_claims
from src.books.real_book_suite import evaluate_real_book_suite, prepare_real_book_suite
from src.books.review_handoff import _review_summary, _validated_handoff, validate_compression_plan
from src.books.review_protocol import review_window_counts
from src.books.semantic_selection import semantic_pairs
from src.core.book_semantic_scorer import BookSemanticScorer, REVISION, encode_book_pairs, load_book_tokenizer


def _output_count(tokenizer, text):
    return len(tokenizer.encode(text, add_special_tokens=False, truncation=False))


def _token_counts(windows, tokenizer):
    """Measure every safe full-cap combination, without ranking any of them."""
    total = longest = variants = over = peak = 0
    for _, _, _, payload, safe_ids, _ in windows:
        data = json.loads(payload)
        encoded, tokens = encode_book_pairs(tokenizer, semantic_pairs(data))
        longest = max(longest, max(len(row["input_ids"]) for row in encoded))
        total += tokens
        if total > TOKEN_BUDGET:
            raise ValueError("Book semantic token budget exceeded before scoring")

        texts = {row["id"]: row["text"].strip() for row in data["source_sentences"]}
        cap = min(SELECTION_CAP, len(set(texts.values())))
        fits = False
        for ids in combinations(safe_ids, cap):
            if len({texts[i] for i in ids}) != cap:
                continue
            count = _output_count(tokenizer, render_selected_claims(payload, ids))
            if count <= 0:
                raise ValueError("Invalid output token count")
            variants += 1
            peak = max(peak, count)
            over += int(count > OUTPUT_CAP)
            fits |= count <= OUTPUT_CAP
        if not fits:
            raise ValueError("No full-cap compression output fits the token budget")
    return {"input_tokens": total, "max_pair_tokens": longest, "max_output_tokens": peak,
            "possible_outputs": variants, "outputs_over_budget": over,
            "all_outputs_fit": over == 0}


def preflight_shared_source(entries, plan, *, model_dir=None):
    """Validate both frozen sources before requesting any reader labels.

    With a local snapshot, only its tokenizer runs. Counts exclude quarantined
    pairs but include the hierarchy's complete UTF-8 source. No output text,
    predictions, reviewer declarations or private work names enter the report.
    """
    report, _ = _check_source(entries, plan, model_dir)
    return report


def _check_source(entries, plan, model_dir):
    validate_compression_plan(entries, plan)
    suite = prepare_real_book_suite(entries)
    works, pending = [], []
    for entry, frozen in zip(entries, plan["works"], strict=True):
        bundle = prepare_compression_review(entry["chapters"], entry["work"])
        counts = review_window_counts(bundle["source"])
        windows, blocked, pairs = _plan(bundle, PAIR_BUDGET)
        selected_cap = sum(min(SELECTION_CAP, len({spans[i-1].text.strip() for i in safe_ids}))
                           for _, _, _, _, safe_ids, spans in windows)
        works.append({**counts, "source_bundle_digest": frozen["source_bundle_digest"],
                      "compression_bundle_digest": bundle["digest"],
                      "compression_windows": len(windows), "planned_pairs": pairs,
                      "quarantined_count": len(blocked), "selected_cap": selected_cap})
        pending.append(windows)

    # Validate every work before even opening the local snapshot.
    tokenizer = None
    if model_dir is not None:
        _, _, tokenizer = load_book_tokenizer(model_dir)
        for row, windows in zip(works, pending, strict=True):
            row["tokens"] = _token_counts(windows, tokenizer)
    result = {"schema": "shared-source-preflight-v1", "suite_digest": suite["digest"],
              "compression_plan_digest": plan["digest"], "counts": suite["counts"],
              "tokenizer_revision": REVISION if model_dir is not None else None,
              "all_outputs_fit": (all(w["tokens"]["all_outputs_fit"] for w in works)
                                  if model_dir is not None else None),
              "works": works, "predictions_run": False, "source_rights_verified": False,
              "real_book_provenance_verified": False, "reviewer_independence_verified": False,
              "semantic_verified": False, "production_approved": False}
    return {**result, "audit_digest": _digest(result)}, tokenizer


def _require_match(saved, current, label):
    if saved != current or _digest(saved) != _digest(current):
        raise ValueError(f"{label} differs from frozen inputs")


def _prepare_comparison(entries, first, second, plan, model_dir, checks):
    if model_dir is None:
        raise ValueError("A pinned local model is required")
    envelope, records = _validated_handoff(entries, first, second, plan)
    review = _review_summary(entries, envelope, records, plan)
    if checks is not None:
        saved_source, saved_review = checks
        _require_match(saved_review, review, "Review preflight")
    source, tokenizer = _check_source(entries, plan, model_dir)
    if checks is not None:
        _require_match(saved_source, source, "Source preflight")
    hierarchy = evaluate_real_book_suite(entries, envelope)
    if (hierarchy["suite_digest"] != source["suite_digest"]
            or hierarchy["review_digest"] != review["review_digest"]
            or hierarchy["label_totals"] != review["label_totals"]):
        raise ValueError("Hierarchy review differs from frozen inputs")
    for row, pre in zip(hierarchy["works"], review["works"], strict=True):
        capacity = pre["hierarchy_capacity"]
        if (row["v22"]["selected"] != capacity["selected"]
                or row["v22"]["true_positive"] > capacity["important_hit_upper_bound"]):
            raise ValueError("Hierarchy selection violates the frozen partitions")

    return records, source, review, hierarchy, tokenizer


def compare_shared_reviews(entries, first, second, plan, *, model_dir, calibration_rows, checks=None):
    """Score once after validating both submissions, budgets and any saved checks.

    A low agreement rate stays visible in the unchanged hierarchy rubric.
    The scorer sees only calibration data and the safe title/sentence pairs.
    """
    records, source, review, hierarchy, _ = _prepare_comparison(
        entries, first, second, plan, model_dir, checks)
    compression = _score_compression(entries, plan, records, source, model_dir, calibration_rows)
    return _comparison_report(source, review, hierarchy, compression)


def _score_compression(entries, plan, records, source, model_dir, calibration_rows):
    """Run the same locked scorer and accounting for a comparison or an explicit replay."""
    scorer = BookSemanticScorer(model_dir, calibration_rows)

    def count(text):
        return _output_count(scorer.adapter.tokenizer, text)

    compression = []
    for entry, check in zip(entries, source["works"], strict=True):
        work = entry["work"]
        reviews, expected = records[work["work_id"]]
        measured = compare_reviewed_compression(
            entry["chapters"], work, reviews, scorer, count, include_partition=True)
        if (measured["work_id"] != work["work_id"]
                or measured["bundle_digest"] != check["compression_bundle_digest"]
                or measured["review_digest"] != expected["review_digest"]
                or measured["selection_capacity"] != expected["selection_capacity"]
                or measured["window_count"] != check["compression_windows"]
                or measured["scored_pairs"] != check["planned_pairs"]
                or measured["input_tokens"] != check["tokens"]["input_tokens"]
                or set(measured["methods"]) != set(plan["methods"])
                or any(m["selected"] != check["selected_cap"] for m in measured["methods"].values())):
            raise ValueError("Compression comparison differs from frozen inputs")
        compression.append(measured)
    return compression


def _comparison_report(source, review, hierarchy, compression):
    result = {"schema": "shared-review-comparison-v1",
              "source_check": source, "review_check": review, "hierarchy": hierarchy,
              "compression": compression, "source_rights_verified": False,
              "real_book_provenance_verified": False, "reviewer_independence_verified": False,
              "semantic_verified": False, "production_approved": False}
    return {**result, "audit_digest": _digest(result)}
