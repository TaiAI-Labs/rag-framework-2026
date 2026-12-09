"""Source-bound, private NLI review; labels are declarations, not certification."""
import hashlib
import json
import unicodedata

from src.core.nli_evidence_pilot import LABELS, MIN_MARGIN, evaluate
from src.core.nli_consensus_diagnostic import compare_consensus

REVIEW_LABELS = (*LABELS, "uncertain")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or "\x00" in value:
        raise ValueError("Invalid review text")
    return value


def prepare_review(sources, proposals, previous=()):
    if not isinstance(sources, list) or len(sources) != 12:
        raise ValueError("Exactly twelve source domains required")
    if not isinstance(proposals, list) or len(proposals) != 36:
        raise ValueError("Exactly 36 proposals required")
    indexed = {}
    for source in sources:
        if not isinstance(source, dict) or set(source) != {
                "domain", "source_id", "edition", "rights_basis", "text"}:
            raise ValueError("Invalid source record")
        for name in ("domain", "source_id", "edition", "rights_basis"):
            text(source[name], 512)
        value = text(source["text"], 12000)
        domain = norm(source["domain"])
        if domain in indexed:
            raise ValueError("Duplicate domain")
        indexed[domain] = {**source, "sha256": hashlib.sha256(value.encode()).hexdigest()}
    for field in ("source_id", "text"):
        if len({norm(s[field]) for s in indexed.values()}) != 12:
            raise ValueError("Duplicate source")
    prior = {field: {norm(row[field]) for row in previous}
             for field in ("id", "domain", "premise", "hypothesis")}
    cases, ids, hypotheses = [], set(), set()
    counts = dict.fromkeys(indexed, 0)
    for row in proposals:
        if not isinstance(row, dict) or set(row) != {"id", "domain", "start", "end", "hypothesis"}:
            raise ValueError("Invalid unlabeled proposal")
        key = norm(text(row["id"], 128))
        domain = norm(text(row["domain"], 512))
        hypothesis = text(row["hypothesis"], 2000)
        if key in ids or norm(hypothesis) in hypotheses or domain not in indexed:
            raise ValueError("Duplicate proposal or unknown source")
        source = indexed[domain]
        a, b = row["start"], row["end"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(source["text"]):
            raise ValueError("Invalid premise offsets")
        premise = text(source["text"][a:b], 2000)
        if any(norm(value) in prior[field] for field, value in (
                ("id", row["id"]), ("domain", row["domain"]),
                ("premise", premise), ("hypothesis", hypothesis))):
            raise ValueError("Proposal overlaps prior evaluation")
        ids.add(key)
        hypotheses.add(norm(hypothesis))
        counts[domain] += 1
        cases.append({"id": row["id"], "domain": source["domain"], "source_id": source["source_id"],
                      "source_sha256": source["sha256"], "start": a, "end": b,
                      "premise": premise, "hypothesis": hypothesis})
    if set(counts.values()) != {3}:
        raise ValueError("Three cases per source domain required")
    payload = {"schema": "private-nli-review-v1", "sources": list(indexed.values()),
               "cases": cases, "labels": list(REVIEW_LABELS), "minimum_margin": MIN_MARGIN,
               "prior_digest": digest(list(previous))}
    return {**payload, "digest": digest(payload)}


def _labels(bundle, review):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid review declaration")
    reviewer = text(review["reviewer_id"], 128)
    if reviewer != reviewer.strip() or any(unicodedata.category(c).startswith("C") for c in reviewer):
        raise ValueError("Invalid reviewer")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale NLI review")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != {c["id"] for c in bundle["cases"]}
            or any(not isinstance(v, str) or v not in REVIEW_LABELS for v in labels.values())):
        raise ValueError("Incomplete or invalid labels")
    return norm(reviewer), labels


def review_status(sources, proposals, reviews, previous=()):
    bundle = prepare_review(sources, proposals, previous)
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Two review declarations required")
    ra, a = _labels(bundle, reviews[0])
    rb, b = _labels(bundle, reviews[1])
    if ra == rb:
        raise ValueError("Distinct reviewer declarations required")
    unresolved = [c["id"] for c in bundle["cases"]
                  if a[c["id"]] != b[c["id"]] or a[c["id"]] == "uncertain"]
    cases = [{**c, "label": a[c["id"]]} for c in bundle["cases"] if c["id"] not in unresolved]
    invalid = [s["domain"] for s in bundle["sources"] if sorted(
        c["label"] for c in cases if c["domain"] == s["domain"]) != sorted(LABELS)]
    return {"bundle_digest": bundle["digest"], "review_digest": digest(list(reviews)),
            "resolved": len(cases), "unresolved_ids": unresolved, "invalid_domains": invalid,
            "ready": not unresolved and not invalid, "cases": cases,
            "reviewer_independence_verified": False, "rights_verified": False,
            "semantic_verified": False, "production_approved": False}


def compare_reviewed(sources, proposals, reviews, scorers, previous=()):
    status = review_status(sources, proposals, reviews, previous)
    if not status["ready"]:
        raise ValueError("NLI review not ready")
    if not isinstance(scorers, dict) or set(scorers) != {"baseline", "candidate"}:
        raise ValueError("Exactly two scorers required")
    cases = status["cases"]
    pairs = tuple((c["premise"], c["hypothesis"]) for c in cases)
    results = {name: evaluate(cases, scorer(pairs), MIN_MARGIN) for name, scorer in scorers.items()}
    a, b = results["baseline"], results["candidate"]
    return {**{k: v for k, v in status.items() if k != "cases"}, "metrics": results,
            "consensus_diagnostic": compare_consensus(cases, a, b),
            "candidate_screen_passed": b["passed"] and b["correct"] >= a["correct"]
                and b["accepted_entailment"] >= a["accepted_entailment"],
            "model_identity_verified": False}
