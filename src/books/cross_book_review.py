"""Private cross-work topic comparison, not inferred agreement or synthesis.

Freeze source, claims, topic vocabulary, per-work budget and policy before
collecting two complete topic declarations. Only previously reviewed and
risk-screened claims may appear. Distinct IDs do not authenticate readers.
"""
import unicodedata

from src.books.claim_review_protocol import (
    RISK_POLICIES, _digest, evaluate_claim_review, prepare_claim_review,
)
from src.books.multilevel_summary import build_multilevel_summary
from src.books.synthesis import PROFILES


MAX_WORKS = 8
MAX_CLAIMS = 1024
MAX_SOURCE_CHARS = 2_000_000
MAX_TOTAL_WORDS = 20_000


def _identity(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def prepare_cross_book_review(entries, topics, *, profile="standard", risk_policy="fidelity_v3"):
    """Freeze a bounded set of works and single-topic label choices."""
    if not isinstance(entries, (list, tuple)) or not 2 <= len(entries) <= MAX_WORKS:
        raise ValueError("Cross-book review requires two to eight works")
    if (not isinstance(topics, (list, tuple)) or not 1 <= len(topics) <= 16
            or any(not isinstance(t, str) or not t.strip() or len(t) > 256
                   or any(ord(c) < 32 for c in t) for t in topics)):
        raise ValueError("Invalid cross-book topics")
    if len({_identity(t) for t in topics}) != len(topics):
        raise ValueError("Duplicate cross-book topics")
    if (not isinstance(profile, str) or profile not in PROFILES
            or len(entries) * PROFILES[profile] > MAX_TOTAL_WORDS):
        raise ValueError("Cross-book profile exceeds aggregate word budget")
    if not isinstance(risk_policy, str) or risk_policy not in RISK_POLICIES:
        raise ValueError("Invalid cross-book risk policy")
    works = []
    work_ids, titles, hashes = set(), set(), set()
    chars = claims = 0
    for n, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or set(entry) != {"chapters", "report", "work"}:
            raise ValueError("Invalid cross-book source record")
        if len(entry["chapters"]) > 16:
            raise ValueError("Cross-book chapter budget exceeded")
        chars += sum(len(c.text) for c in entry["chapters"])
        if chars > MAX_SOURCE_CHARS:
            raise ValueError("Cross-book source budget exceeded")
        bundle = prepare_claim_review(entry["chapters"], entry["report"], entry["work"])
        work = bundle["work"]
        identity, title = _identity(work["work_id"]), _identity(work["title"])
        if not identity or not title or identity in work_ids or title in titles:
            raise ValueError("Duplicate cross-book work identity or title")
        work_ids.add(identity)
        titles.add(title)
        for chapter in bundle["chapters"]:
            if chapter["source_sha256"] in hashes:
                raise ValueError("Duplicate exact chapter source across suite")
            hashes.add(chapter["source_sha256"])
            claims += len(chapter["claims"])
            if claims > MAX_CLAIMS:
                raise ValueError("Cross-book claim budget exceeded")
        works.append({"namespace": f"W{n}", "bundle": bundle})
    payload = {"schema": "cross-book-topic-review-v1", "works": works,
               "topics": [{"id": f"T{i}", "title": t} for i, t in enumerate(topics, 1)],
               "profile": profile, "risk_policy": risk_policy,
               "word_cap_per_work": PROFILES[profile], "claim_count": claims,
               "source_chars": chars, "label_scope": "one_declared_topic_per_claim"}
    return {**payload, "digest": _digest(payload)}


def _topic_labels(review, bundle, ids):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid cross-book topic review")
    reviewer = review["reviewer_id"]
    if (not isinstance(reviewer, str) or not reviewer.strip() or reviewer != reviewer.strip()
            or len(reviewer) > 128 or any(ord(c) < 32 for c in reviewer)):
        raise ValueError("Invalid topic reviewer declaration")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale cross-book review digest")
    labels = review["labels"]
    vocabulary = {t["id"] for t in bundle["topics"]} | {"other", "uncertain"}
    if (not isinstance(labels, dict) or set(labels) != ids
            or any(not isinstance(v, str) or v not in vocabulary for v in labels.values())):
        raise ValueError("Incomplete or invalid cross-book topic labels")
    return _identity(reviewer), labels


def compare_reviewed_works(entries, topics, claim_reviews, topic_reviews,
                           *, profile="standard", risk_policy="fidelity_v3"):
    """Group exact reviewed claims by agreed topic, never infer relations.

    Claim reviews are keyed by original work_id; topic reviews label every
    namespaced candidate. All declarations are checked before assembly.
    """
    bundle = prepare_cross_book_review(entries, topics, profile=profile, risk_policy=risk_policy)
    original = {f"{w['namespace']}.{row['id']}": (w, c, row)
                for w in bundle["works"] for c in w["bundle"]["chapters"] for row in c["claims"]}
    ids = set(original)
    if not isinstance(topic_reviews, (list, tuple)) or len(topic_reviews) != 2:
        raise ValueError("Exactly two cross-book topic reviews required")
    ra, a = _topic_labels(topic_reviews[0], bundle, ids)
    rb, b = _topic_labels(topic_reviews[1], bundle, ids)
    if ra == rb:
        raise ValueError("Distinct topic reviewer declarations required")
    agreed = {k: a[k] for k in ids if a[k] == b[k] and a[k] != "uncertain"}
    topic_ids = {t["id"] for t in bundle["topics"]}
    if not isinstance(claim_reviews, dict) or set(claim_reviews) != {
            w["bundle"]["work"]["work_id"] for w in bundle["works"]}:
        raise ValueError("Incomplete cross-book claim reviews")
    for entry in entries:
        evaluate_claim_review(entry["chapters"], entry["report"], entry["work"],
                              claim_reviews[entry["work"]["work_id"]])
    sections = {t["id"]: [] for t in bundle["topics"]}
    ledger, work_rows = {}, []
    for entry, frozen in zip(entries, bundle["works"], strict=True):
        namespace = frozen["namespace"]
        work = frozen["bundle"]["work"]
        levels = build_multilevel_summary(entry["chapters"], entry["report"], entry["work"],
                                          claim_reviews[work["work_id"]], risk_policy=risk_policy)
        if levels["bundle_digest"] != frozen["bundle"]["digest"]:
            raise ValueError("Cross-book claim bundle mismatch")
        level = next(p for p in levels["profiles"] if p["profile"] == profile)
        def qualified(keys):
            return {f"{namespace}.{k}" for k in keys}
        selected = qualified(level["selected_ids"])
        excluded = qualified(r["id"] for r in levels["excluded_claims"])
        budget = qualified(level["budget_omitted_ids"])
        population = {k for k in ids if k.startswith(namespace + ".")}
        if (selected & excluded or selected & budget or excluded & budget
                or selected | excluded | budget != population):
            raise ValueError("Incomplete cross-book claim partition")
        for k in excluded:
            ledger[k] = "risk_or_review_excluded"
        for k in budget:
            ledger[k] = "budget_omitted"
        seen = set()
        for chapter in level["chapters"]:
            for row in chapter["claims"]:
                key = f"{namespace}.{row['id']}"
                _, source, expected = original[key]
                if (key in seen or key not in selected or row != expected
                        or chapter["key"] != source["key"]
                        or chapter["source_sha256"] != source["source_sha256"]):
                    raise ValueError("Cross-book source or citation mismatch")
                seen.add(key)
                topic = agreed.get(key)
                if topic in topic_ids:
                    sections[topic].append({"qualified_id": key, "namespace": namespace,
                                            "work_id": work["work_id"], "edition": work["edition"],
                                            "chapter_key": source["key"],
                                            "source_sha256": source["source_sha256"], **row})
                    ledger[key] = "included"
                else:
                    ledger[key] = "other_topic" if topic == "other" else "topic_unresolved"
        if seen != selected:
            raise ValueError("Incomplete cross-book selected claim accounting")
        work_rows.append({"namespace": namespace, "work_id": work["work_id"], "title": work["title"],
                          "edition": work["edition"], "bundle_digest": levels["bundle_digest"],
                          "claim_review_digest": levels["review_digest"],
                          "multilevel_audit_digest": levels["audit_digest"],
                          "source_profile_word_count": level["word_count"],
                          "claim_count": len(population)})
    if set(ledger) != ids:
        raise RuntimeError("Incomplete cross-book ledger")
    results = []
    for topic in bundle["topics"]:
        rows = sections[topic["id"]]
        participants = sorted({r["namespace"] for r in rows})
        results.append({**topic, "claims": rows, "participating_works": participants,
                        "works_without_selected_claims": [w["namespace"] for w in work_rows
                                                          if w["namespace"] not in participants],
                        "status": ("multiple_works_represented" if len(participants) >= 2
                                   else "one_work_represented" if participants else "none_selected")})
    payload = {"schema": "cross-book-reviewed-topic-map-v1", "bundle_digest": bundle["digest"],
               "topic_review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": topic_reviews}),
               "profile": profile, "risk_policy": risk_policy, "works": work_rows,
               "claim_count": len(ids), "included_claims": sum(v == "included" for v in ledger.values()),
               "topics": results, "ledger": [{"id": k, "status": ledger[k]} for k in sorted(ids)],
               "scope": "private_topic_grouping_not_semantic_relationship_inference",
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "semantic_verified": False, "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
