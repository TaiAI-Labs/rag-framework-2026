"""Offline blind review handoff; no predictions or automatic labels."""

from src.books.claim_review_protocol import _digest
from src.books.real_book_suite import _review_plan, prepare_real_book_suite
from src.books.review_protocol import _reviewer_identity, hierarchy_capacity


def reviewer_template(entries, reviewer_id):
    _reviewer_identity(reviewer_id)
    suite = prepare_real_book_suite(entries)
    return {
        "suite_digest": suite["digest"],
        "reviews": [
            {"work_id": row["bundle"]["work"]["work_id"],
             "review": {
                 "reviewer_id": reviewer_id,
                 "bundle_digest": row["bundle"]["digest"],
                 "labels": {s["id"]: "" for c in row["bundle"]["chapters"]
                            for s in c["sentences"]}}}
            for row in suite["works"]
        ],
    }


def assemble_reviewer_files(entries, first, second):
    """Reject incomplete, stale or duplicate-reader submissions before scoring."""
    suite = prepare_real_book_suite(entries)
    ids = {row["bundle"]["work"]["work_id"] for row in suite["works"]}
    def collect(submission):
        if (not isinstance(submission, dict)
                or set(submission) != {"suite_digest", "reviews"}
                or submission["suite_digest"] != suite["digest"]):
            raise ValueError("Stale or invalid reviewer submission")
        rows = submission["reviews"]
        if not isinstance(rows, list) or len(rows) != len(ids):
            raise ValueError("Incomplete reviewer submission")
        result = {}
        readers = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"work_id", "review"}:
                raise ValueError("Invalid reviewer work record")
            key = row["work_id"]
            if not isinstance(key, str) or key not in ids or key in result:
                raise ValueError("Invalid or duplicate work ID")
            review = row["review"]
            if not isinstance(review, dict):
                raise ValueError("Invalid reviewer record")
            readers.add(_reviewer_identity(review.get("reviewer_id")))
            result[key] = review
        if len(readers) != 1:
            raise ValueError("One reviewer identity per submission required")
        return result, readers
    a, reader_a = collect(first)
    b, reader_b = collect(second)
    if reader_a == reader_b:
        raise ValueError("Distinct reviewer declarations required")
    envelope = {"suite_digest": suite["digest"],
                "reviews": [{"work_id": row["bundle"]["work"]["work_id"],
                             "reviews": [a[row["bundle"]["work"]["work_id"]],
                                         b[row["bundle"]["work"]["work_id"]]]}
                            for row in suite["works"]]}
    _review_plan(suite, envelope)
    return envelope



def prepare_compression_handoff(entries):
    """Freeze compression policy alongside the identical hierarchy source."""
    from src.books.compression_review import prepare_compression_review

    suite = prepare_real_book_suite(entries)
    works = []
    for entry, row in zip(entries, suite["works"], strict=True):
        bundle = prepare_compression_review(entry["chapters"], entry["work"])
        if bundle["source"] != row["bundle"]:
            raise ValueError("Compression source differs from hierarchy source")
        works.append({"work_id": entry["work"]["work_id"],
                      "source_bundle_digest": row["bundle"]["digest"],
                      "compression_bundle_digest": bundle["digest"],
                      "window_sentences": bundle["window_sentences"],
                      "selection_cap": bundle["selection_cap"],
                      "output_cap": bundle["output_cap"],
                      "selection_budget": bundle["selection_budget"]})
    payload = {"schema": "compression-handoff-plan-v1",
               "suite_digest": suite["digest"], "works": works,
               "methods": ["lexical_partition", "semantic_global", "hybrid_rrf", "semantic_partition"]}
    return {**payload, "digest": _digest(payload)}


def validate_compression_plan(entries, plan):
    expected = prepare_compression_handoff(entries)
    # Python equality alone treats e.g. 3.0 as the frozen integer 3.
    if plan != expected or _digest(plan) != _digest(expected):
        raise ValueError("Stale or invalid compression handoff plan")


def _validated_handoff(entries, first, second, plan):
    """Check all works before returning any individual export or summary."""
    from src.books.compression_review import preflight_compression_reviews

    validate_compression_plan(entries, plan)
    envelope = assemble_reviewer_files(entries, first, second)
    records = {}
    for entry, frozen, row in zip(entries, plan["works"], envelope["reviews"], strict=True):
        if row["work_id"] != frozen["work_id"]:
            raise ValueError("Compression handoff work mismatch")
        reviews = [{"reviewer_id": review["reviewer_id"],
                    "bundle_digest": frozen["compression_bundle_digest"],
                    "labels": dict(review["labels"])} for review in row["reviews"]]
        summary = preflight_compression_reviews(entry["chapters"], entry["work"], reviews)
        records[row["work_id"]] = (reviews, summary)
    return envelope, records


def preflight_shared_reviews(entries, first, second, plan):
    """Summarize both frozen protocols without predictions or reader identifiers."""
    envelope, records = _validated_handoff(entries, first, second, plan)
    return _review_summary(entries, envelope, records, plan)


def _review_summary(entries, envelope, records, plan):
    suite = prepare_real_book_suite(entries)
    rubric = suite["rubric"]
    works = []
    for row in suite["works"]:
        bundle = row["bundle"]
        reviews, summary = records[bundle["work"]["work_id"]]
        works.append({**summary, "hierarchy_capacity": hierarchy_capacity(bundle, reviews, rubric)})
    totals = {name: sum(work[name] for work in works)
              for name in ("agreed_important", "agreed_other", "unresolved")}
    checks = {
        "minimum_agreed_important": totals["agreed_important"] >= rubric["min_agreed_important"],
        "resolved_fraction_per_work": all(
            work["resolved_fraction"] >= rubric["min_resolved_fraction_per_work"] for work in works),
    }
    result = {"schema": "shared-review-preflight-v1", "suite_digest": suite["digest"],
              "review_digest": _digest(envelope), "compression_plan_digest": plan["digest"],
              "counts": suite["counts"], "label_totals": totals, "label_checks": checks,
              "works": works, "predictions_run": False, "source_rights_verified": False,
              "real_book_provenance_verified": False, "reviewer_independence_verified": False,
              "semantic_verified": False, "production_approved": False}
    return {**result, "audit_digest": _digest(result)}


def export_compression_review(entries, first, second, plan, work_id, reader):
    """Copy declared salience labels only after verifying both full submissions.

    Operator must have frozen both protocols before predictions and informed
    readers of the common rubric. Matching digests do not establish chronology,
    rights or human independence. Never run a model or create new labels.
    """
    if reader not in ("a", "b") or not isinstance(work_id, str):
        raise ValueError("Invalid compression export selector")
    _, records = _validated_handoff(entries, first, second, plan)
    if work_id not in records:
        raise ValueError("Unknown compression handoff work")
    reviews, _ = records[work_id]
    return reviews[0 if reader == "a" else 1]
