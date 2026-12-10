"""Offline blind review handoff; no predictions or automatic labels."""

from src.books.real_book_suite import _identity, _review_plan, prepare_real_book_suite


def reviewer_template(entries, reviewer_id):
    if (not isinstance(reviewer_id, str) or not reviewer_id.strip()
            or reviewer_id != reviewer_id.strip() or len(reviewer_id) > 128
            or "\x00" in reviewer_id):
        raise ValueError("Invalid reviewer declaration")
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
            name = review.get("reviewer_id")
            if (not isinstance(name, str) or not name.strip()
                    or name != name.strip() or len(name) > 128 or "\x00" in name):
                raise ValueError("Invalid reviewer declaration")
            readers.add(_identity(name))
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
    from src.books.claim_review_protocol import _digest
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


def export_compression_review(entries, first, second, plan, work_id, reader):
    """Copy declared salience labels only after verifying both full submissions.

    Operator must have frozen both protocols before predictions and informed
    readers of the common rubric. Matching digests do not establish chronology,
    rights or human independence. Never run a model or create new labels.
    """
    from src.books.compression_review import preflight_compression_reviews

    if plan != prepare_compression_handoff(entries):
        raise ValueError("Stale or invalid compression handoff plan")
    if reader not in ("a", "b") or not isinstance(work_id, str):
        raise ValueError("Invalid compression export selector")
    envelope = assemble_reviewer_files(entries, first, second)
    selected = None
    for entry, frozen, row in zip(entries, plan["works"], envelope["reviews"], strict=True):
        if row["work_id"] != frozen["work_id"]:
            raise ValueError("Compression handoff work mismatch")
        reviews = [{"reviewer_id": review["reviewer_id"],
                    "bundle_digest": frozen["compression_bundle_digest"],
                    "labels": dict(review["labels"])} for review in row["reviews"]]
        preflight_compression_reviews(entry["chapters"], entry["work"], reviews)
        if row["work_id"] == work_id:
            selected = reviews[0 if reader == "a" else 1]
    if selected is None:
        raise ValueError("Unknown compression handoff work")
    return selected
