"""Cross-work entity identity review, not automatic entity merging.

Exact normalized names within a reviewed topic are candidate signals only.
All endpoints are rebuilt from source-bound, independently declared bindings.
No transitive closure, inferred equivalence, attribute merging or production
approval. Distinct reviewer declarations do not authenticate human identity.
"""
from itertools import combinations
import unicodedata

from src.books.claim_review_protocol import _digest
from src.books.cross_book_review import _identity
from src.books.entity_attribute_binding import assemble_entity_bindings

MAX_PAIRS = 256
LABELS = ("same_entity", "different_entity", "uncertain")


def prepare_entity_resolution(entries, topics, claim_reviews, topic_reviews,
                              proposals, binding_reviews, *, profile="standard",
                              risk_policy="fidelity_v3", limit=MAX_PAIRS):
    if type(limit) is not int or not 1 <= limit <= MAX_PAIRS:
        raise ValueError("Invalid entity resolution pair budget")
    bindings = assemble_entity_bindings(
        entries, topics, claim_reviews, topic_reviews, proposals, binding_reviews,
        profile=profile, risk_policy=risk_policy)
    claims = {row["qualified_id"]: (topic["id"], row)
              for topic in bindings["topic_map"]["topics"] for row in topic["claims"]}
    mentions = []
    for binding in bindings["bindings"]:
        topic_id, claim = claims[binding["claim_id"]]
        entity = binding["spans"]["entity"]
        mentions.append({"id": binding["id"], "claim_id": binding["claim_id"],
                         "topic_id": topic_id, "work_id": claim["work_id"],
                         "edition": claim["edition"], "chapter_key": claim["chapter_key"],
                         "source_sha256": claim["source_sha256"], "entity": entity,
                         "claim_text": claim["text"], "evidence": claim["evidence"]})
    pairs = []
    eligible = 0
    for left, right in combinations(mentions, 2):
        if (left["work_id"] == right["work_id"] or left["topic_id"] != right["topic_id"]
                or _identity(left["entity"]["text"]) != _identity(right["entity"]["text"])):
            continue
        eligible += 1
        if len(pairs) < limit:
            pairs.append({"id": f"E{len(pairs)+1}", "left": left["id"],
                          "right": right["id"], "signal": "normalized_literal_match"})
    payload = {"schema": "cross-book-entity-resolution-review-v1",
               "binding_audit_digest": bindings["audit_digest"], "mentions": mentions,
               "pairs": pairs, "eligible_pairs": eligible, "pair_budget": limit,
               "budget_omitted_pairs": eligible - len(pairs), "labels": list(LABELS),
               "scope": "same_topic_cross_work_literal_candidates_only"}
    return {**payload, "digest": _digest(payload)}


def _review(declaration, bundle):
    if not isinstance(declaration, dict) or set(declaration) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid entity identity review")
    name = declaration["reviewer_id"]
    if (not isinstance(name, str) or not name.strip() or name != name.strip()
            or len(name) > 128 or any(unicodedata.category(c).startswith("C") for c in name)):
        raise ValueError("Invalid entity reviewer")
    if declaration["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale entity identity review")
    labels = declaration["labels"]
    if (not isinstance(labels, dict) or set(labels) != {r["id"] for r in bundle["pairs"]}
            or any(not isinstance(value, str) or value not in LABELS for value in labels.values())):
        raise ValueError("Incomplete entity identity labels")
    return _identity(name), labels


def resolve_reviewed_entity_pairs(entries, topics, claim_reviews, topic_reviews,
                                  proposals, binding_reviews, identity_reviews, *,
                                  profile="standard", risk_policy="fidelity_v3", limit=MAX_PAIRS):
    bundle = prepare_entity_resolution(
        entries, topics, claim_reviews, topic_reviews, proposals, binding_reviews,
        profile=profile, risk_policy=risk_policy, limit=limit)
    if not isinstance(identity_reviews, (list, tuple)) or len(identity_reviews) != 2:
        raise ValueError("Exactly two entity identity reviews required")
    ra, a = _review(identity_reviews[0], bundle)
    rb, b = _review(identity_reviews[1], bundle)
    if ra == rb:
        raise ValueError("Distinct entity reviewers required")
    ledger = []
    for pair in bundle["pairs"]:
        key = pair["id"]
        label = a[key] if a[key] == b[key] and a[key] != "uncertain" else "unresolved"
        ledger.append({**pair, "status": label})
    payload = {"schema": "cross-book-reviewed-entity-pairs-v1",
               "bundle_digest": bundle["digest"],
               "review_digest": _digest({"bundle": bundle["digest"], "reviews": identity_reviews}),
               "mentions": bundle["mentions"], "pair_ledger": ledger,
               "counts": {label: sum(row["status"] == label for row in ledger)
                          for label in ("same_entity", "different_entity", "unresolved")},
               "budget_omitted_pairs": bundle["budget_omitted_pairs"],
               "scope": bundle["scope"], "transitive_closure": False,
               "entities_merged": False, "entity_resolution_verified": False,
               "reviewer_independence_verified": False, "semantic_verified": False,
               "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
