"""Local source-bound two-reviewer extractive evaluation, not identity verification."""
from hashlib import sha256
import json
import unicodedata

from src.books.windowed_summary import _window_ranges, reduce_windows, summarize_windows
from src.core.book_intelligence import _check_chapters, _spans, analyze_book, digest

LABELS = frozenset(("important", "other", "uncertain"))
MAX_REVIEW_SENTENCES = 512
REVIEW_WINDOW_LIMITS = {"max_units": 4096, "max_sentences": 32}


def _utf8_bytes(text):
    return len(text.encode("utf-8"))


def _chapter_ranges(chapter):
    starts = [s["start"] for s in chapter["sentences"]]
    return _window_ranges(chapter["text"], starts, _utf8_bytes, **REVIEW_WINDOW_LIMITS)


def review_window_counts(bundle):
    """Use the hierarchy's exact boundary rules without running a selector."""
    count = total = largest = 0
    for chapter in bundle["chapters"]:
        for *_, units in _chapter_ranges(chapter):
            count += 1
            total += units
            largest = max(largest, units)
    return {"hierarchy_windows": count, "source_utf8_bytes": total, "max_window_bytes": largest}


def hierarchy_capacity(bundle, reviews, rubric):
    """Post-label upper bound for both stages of V2.2, ignoring ranking."""
    first, second = (review["labels"] for review in reviews)
    important = {k for k, label in first.items() if label == second[k] == "important"}
    sections = rubric["sections_per_chapter"]

    def eligible(flags):
        # Each equal-count group can supply exactly one candidate. A hit
        # remains possible only when its group contains an important span.
        n = len(flags)
        k = min(sections, n)
        return [any(flags[i*n//k:(i+1)*n//k]) for i in range(k)]

    selected = hits = 0
    for chapter in bundle["chapters"]:
        flags = [row["id"] in important for row in chapter["sentences"]]
        candidates = []
        for a, b, *_ in _chapter_ranges(chapter):
            candidates.extend(eligible(flags[a:b]))
        groups = eligible(candidates)
        selected += len(groups)
        hits += sum(groups)
    precision, recall = hits / selected, hits / len(important)
    return {"selected": selected, "important_hit_upper_bound": hits,
            "precision_conservative_upper_bound": precision, "recall_upper_bound": recall,
            "floors_excluded_by_partitions": (precision < rubric["min_conservative_precision_per_work"]
                                               or recall < rubric["min_recall_per_work"])}


def _reviewer_identity(value):
    """Compare declared aliases consistently without rewriting the submissions."""
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 128
            or any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in value)):
        raise ValueError("Invalid reviewer declaration")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def prepare_review(chapters, work):
    """Freeze authorized source, edition and every original candidate sentence."""
    _check_chapters(chapters)
    required = {"work_id", "title", "edition", "source_url", "rights_basis"}
    if not isinstance(work, dict) or set(work) != required:
        raise ValueError("Invalid work metadata")
    if any(not isinstance(v, str) or not v.strip() or len(v) > 2048 or "\x00" in v
           for v in work.values()):
        raise ValueError("Invalid work metadata value")
    if len(chapters) > 16:
        raise ValueError("Too many review chapters")
    records = []
    total = 0
    for i, chapter in enumerate(chapters, 1):
        fingerprint = digest(chapter.text)
        spans = _spans(chapter, fingerprint)
        total += len(spans)
        if total > MAX_REVIEW_SENTENCES:
            raise ValueError("Review sentence budget exceeded")
        records.append({"key": chapter.key, "title": chapter.title, "sha256": fingerprint,
                        "text": chapter.text, "sentences": [
                            {"id": f"C{i}.S{j}", "start": e.start, "end": e.end, "text": e.text}
                            for j, e in enumerate(spans, 1)]})
    payload = {"schema": "book-review-v1", "work": dict(work), "chapters": records}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return {**payload, "digest": sha256(encoded).hexdigest()}


def _labels(review, bundle, ids):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid review record")
    reviewer = _reviewer_identity(review["reviewer_id"])
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale review digest")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != ids
            or any(not isinstance(v, str) or v not in LABELS for v in labels.values())):
        raise ValueError("Incomplete or invalid labels")
    return reviewer, labels


def evaluate_review(chapters, work, reviews, *, sections=4):
    """Compare equal excerpt budgets, score only unanimous resolved labels.

    Reviewer IDs and rights metadata are declarations. Human independence,
    rights, and release approval must be checked separately by the owner.
    """
    bundle = prepare_review(chapters, work)
    if type(sections) is not int or not 1 <= sections <= 8:
        raise ValueError("Invalid selection budget")
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Exactly two reviews required")
    ids = {s["id"] for c in bundle["chapters"] for s in c["sentences"]}
    r1, a = _labels(reviews[0], bundle, ids)
    r2, b = _labels(reviews[1], bundle, ids)
    if r1 == r2:
        raise ValueError("Distinct reviewer declarations required")
    important = {k for k in ids if a[k] == b[k] == "important"}
    other = {k for k in ids if a[k] == b[k] == "other"}
    resolved = important | other
    if not important or not other:
        raise ValueError("Review requires agreed important and other sentences")
    lookup = {(c["key"], c["sha256"], s["start"], s["end"], s["text"]): s["id"]
              for c in bundle["chapters"] for s in c["sentences"]}

    def selections(records):
        selected = set()
        for record in records:
            for e in record["outline"]:
                key = (e.chapter_key, e.chapter_sha256, e.start, e.end, e.text)
                if key not in lookup or lookup[key] in selected:
                    raise ValueError("Unverified or duplicate prediction")
                selected.add(lookup[key])
        return selected

    # Labels never enter either extractive algorithm.
    baseline = analyze_book(chapters, sections_per_chapter=sections)
    windows = summarize_windows(chapters, _utf8_bytes, **REVIEW_WINDOW_LIMITS, sections=sections)
    reduced = reduce_windows(chapters, windows, _utf8_bytes, **REVIEW_WINDOW_LIMITS, sections=sections)

    def metrics(selected):
        tp = len(selected & important)
        fp = len(selected & other)
        fn = len(important - selected)
        unresolved = len(selected - resolved)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn)
        return {"selected": len(selected), "true_positive": tp, "false_positive": fp,
                "false_negative": fn, "unresolved_selected": unresolved,
                "precision_resolved": precision, "recall_resolved": recall,
                "f1_resolved": 2 * precision * recall / (precision + recall) if precision + recall else 0.0}

    return {"schema": "book-review-metrics-v1", "bundle_digest": bundle["digest"],
            "work_id": work["work_id"], "chapters": len(chapters), "sentences": len(ids),
            "agreed_important": len(important), "agreed_other": len(other),
            "unresolved": len(ids-resolved), "exact_label_agreement": sum(a[k] == b[k] for k in ids)/len(ids),
            "resolved_fraction": len(resolved)/len(ids), "sections_per_chapter": sections,
            "v1": metrics(selections(baseline["chapters"])),
            "v22": metrics(selections(reduced["chapters"])),
            "reviewer_independence_verified": False, "production_approved": False}
