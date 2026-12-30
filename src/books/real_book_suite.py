"""Private multi-work acceptance protocol for extractive book summaries.

The suite freezes source, genre declarations and a quality rubric before
review. It cannot authenticate readers, rights, real-book provenance or the
time at which labels were produced. Synthetic tests are not book acceptance.
"""
import unicodedata

from src.books.claim_review_protocol import _digest
from src.books.review_protocol import _labels, evaluate_review, prepare_review


GENRES = frozenset(("fiction", "history", "biography", "philosophy", "science",
                    "practical", "essays", "nonfiction"))
MAX_WORKS = 8
MAX_SENTENCES = 2048
MAX_SOURCE_CHARS = 2_000_000


def _identity(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _rubric():
    return {"min_works": 3, "min_genres": 2, "min_chapters": 6,
            "min_agreed_important": 12, "sections_per_chapter": 4,
            "min_resolved_fraction_per_work": 0.8,
            "min_conservative_precision_per_work": 0.8,
            "min_recall_per_work": 0.8,
            "macro_conservative_f1_no_regression": True}


def prepare_real_book_suite(entries):
    """Freeze complete source bundles and rubric; do not include predictions."""
    if not isinstance(entries, (list, tuple)) or not 3 <= len(entries) <= MAX_WORKS:
        raise ValueError("Suite requires three to eight declared works")
    records = []
    work_ids, titles, source_hashes, genres = set(), set(), set(), set()
    chapters_count = sentences_count = chars = 0
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"genre", "work", "chapters"}:
            raise ValueError("Invalid suite work record")
        genre = entry["genre"]
        if not isinstance(genre, str) or genre not in GENRES:
            raise ValueError("Invalid declared prose genre")
        bundle = prepare_review(entry["chapters"], entry["work"])
        work = bundle["work"]
        key, title = _identity(work["work_id"]), _identity(work["title"])
        if not key or not title or key in work_ids or title in titles:
            raise ValueError("Duplicate declared work identity or title")
        work_ids.add(key)
        titles.add(title)
        genres.add(genre)
        for chapter in bundle["chapters"]:
            if not chapter["sentences"]:
                raise ValueError("Empty review chapter")
            if chapter["sha256"] in source_hashes:
                raise ValueError("Duplicate exact chapter source in suite")
            source_hashes.add(chapter["sha256"])
            chapters_count += 1
            sentences_count += len(chapter["sentences"])
            chars += len(chapter["text"])
            if sentences_count > MAX_SENTENCES or chars > MAX_SOURCE_CHARS:
                raise ValueError("Suite source budget exceeded")
        records.append({"genre": genre, "bundle": bundle})
    if len(genres) < 2 or chapters_count < 6:
        raise ValueError("Suite requires two genres and six chapters")
    payload = {"schema": "real-book-suite-v1", "rubric": _rubric(), "works": records,
               "counts": {"works": len(records), "genres": len(genres),
                          "chapters": chapters_count, "sentences": sentences_count,
                          "source_chars": chars}}
    return {**payload, "digest": _digest(payload)}


def _review_plan(suite, envelope):
    """Check the complete suite and all labels before invoking any selector."""
    if (not isinstance(envelope, dict) or set(envelope) != {"suite_digest", "reviews"}
            or envelope["suite_digest"] != suite["digest"]):
        raise ValueError("Stale or invalid suite review envelope")
    rows = envelope["reviews"]
    if not isinstance(rows, list) or len(rows) != len(suite["works"]):
        raise ValueError("Incomplete suite reviews")
    by_work = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"work_id", "reviews"}:
            raise ValueError("Invalid suite review record")
        key = row["work_id"]
        if not isinstance(key, str) or key in by_work:
            raise ValueError("Invalid or duplicate review work ID")
        by_work[key] = row["reviews"]
    if set(by_work) != {r["bundle"]["work"]["work_id"] for r in suite["works"]}:
        raise ValueError("Suite review work IDs do not match")
    plan = []
    pair = None
    for record in suite["works"]:
        bundle = record["bundle"]
        reviews = by_work[bundle["work"]["work_id"]]
        if not isinstance(reviews, list) or len(reviews) != 2:
            raise ValueError("Exactly two reviews per work required")
        ids = {s["id"] for c in bundle["chapters"] for s in c["sentences"]}
        ra, a = _labels(reviews[0], bundle, ids)
        rb, b = _labels(reviews[1], bundle, ids)
        if ra == rb:
            raise ValueError("Distinct reviewer declarations required")
        if pair is None:
            pair = {ra, rb}
        elif pair != {ra, rb}:
            raise ValueError("The same two reviewer declarations are required across works")
        if not any(a[k] == b[k] == "important" for k in ids):
            raise ValueError("No agreed important sentences")
        if not any(a[k] == b[k] == "other" for k in ids):
            raise ValueError("No agreed other sentences")
        plan.append(reviews)
    return plan


def _conservative_metrics(metrics):
    # Unresolved selected items count in the precision denominator, but never
    # as a true positive. Keep the existing resolved-only metrics alongside.
    tp, fp, fn = (metrics[k] for k in ("true_positive", "false_positive", "false_negative"))
    selected, unresolved = metrics["selected"], metrics["unresolved_selected"]
    if (any(type(n) is not int or n < 0 for n in (tp, fp, fn, selected, unresolved))
            or selected != tp + fp + unresolved or tp + fn == 0):
        raise ValueError("Inconsistent suite selection metrics")
    precision = tp / selected if selected else 0.0
    recall = tp / (tp + fn)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {**metrics, "precision_conservative": precision, "recall": recall,
            "f1_conservative": f1}


def evaluate_real_book_suite(entries, envelope):
    """Apply the frozen rubric to V1 versus V2.2 at equal four-excerpt caps."""
    suite = prepare_real_book_suite(entries)
    plan = _review_plan(suite, envelope)
    rubric = suite["rubric"]
    results = []
    for entry, frozen, reviews in zip(entries, suite["works"], plan, strict=True):
        result = evaluate_review(entry["chapters"], entry["work"], reviews,
                                 sections=rubric["sections_per_chapter"])
        if result["bundle_digest"] != frozen["bundle"]["digest"]:
            raise ValueError("Review source digest mismatch")
        baseline = _conservative_metrics(result["v1"])
        candidate = _conservative_metrics(result["v22"])
        checks = {"resolved_fraction": result["resolved_fraction"] >= rubric["min_resolved_fraction_per_work"],
                  "precision": candidate["precision_conservative"] >= rubric["min_conservative_precision_per_work"],
                  "recall": candidate["recall"] >= rubric["min_recall_per_work"]}
        results.append({"work_id": result["work_id"], "genre": entry["genre"],
                        "bundle_digest": result["bundle_digest"],
                        "chapters": result["chapters"], "sentences": result["sentences"],
                        "agreed_important": result["agreed_important"],
                        "agreed_other": result["agreed_other"], "unresolved": result["unresolved"],
                        "resolved_fraction": result["resolved_fraction"],
                        "exact_label_agreement": result["exact_label_agreement"],
                        "v1": baseline, "v22": candidate, "checks": checks})
    macro = {mode: sum(row[mode]["f1_conservative"] for row in results) / len(results)
             for mode in ("v1", "v22")}
    totals = {key: sum(row[key] for row in results)
              for key in ("agreed_important", "agreed_other", "unresolved")}
    gates = {"minimum_agreed_important": totals["agreed_important"] >= rubric["min_agreed_important"],
             "every_work_meets_floors": all(all(row["checks"].values()) for row in results),
             "macro_f1_no_regression": macro["v22"] >= macro["v1"]}
    payload = {"schema": "real-book-suite-metrics-v1", "suite_digest": suite["digest"],
               "review_digest": _digest(envelope), "rubric": rubric, "counts": suite["counts"],
               "label_totals": totals, "macro_conservative_f1": macro, "works": results,
               "gates": gates, "declared_review_quality_gate_passed": all(gates.values()),
               "real_book_provenance_verified": False, "reviewer_independence_verified": False,
               "source_rights_verified": False, "semantic_verified": False,
               "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
