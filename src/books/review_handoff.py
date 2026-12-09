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
