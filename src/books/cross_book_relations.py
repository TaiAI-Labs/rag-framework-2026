"""Private pairwise cross-book relation review; never automatic semantic inference."""
from src.books.claim_review_protocol import _digest
from src.books.cross_book_review import (
    _identity, compare_reviewed_works, prepare_cross_book_review,
)

RELATIONS = ("agreement", "contradiction", "complementary", "different_scope", "none", "uncertain")
MAX_PAIRS = 256


def prepare_cross_book_relations(entries, topics, pairs, *, profile="standard", risk_policy="fidelity_v3"):
    """Freeze symmetric proposals and complete source before relation declarations.

    Agreement/contradiction are pair-specific reviewer judgments, not author
    intent or truth. Contradiction requires incompatible propositions under
    the same subject, conditions and scope. Different scope is not contradiction.
    """
    source = prepare_cross_book_review(entries, topics, profile=profile, risk_policy=risk_policy)
    owners = {f"{w['namespace']}.{row['id']}": w["namespace"]
              for w in source["works"] for c in w["bundle"]["chapters"] for row in c["claims"]}
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= MAX_PAIRS:
        raise ValueError("Invalid cross-book relation pair budget")
    seen, proposals = set(), []
    for i, pair in enumerate(pairs, 1):
        if not isinstance(pair, dict) or set(pair) != {"left", "right"}:
            raise ValueError("Invalid cross-book relation pair")
        left, right = pair["left"], pair["right"]
        if (not isinstance(left, str) or not isinstance(right, str)
                or left not in owners or right not in owners or owners[left] == owners[right]):
            raise ValueError("Pair must reference two distinct works")
        key = tuple(sorted((left, right)))
        if key in seen:
            raise ValueError("Duplicate symmetric relation pair")
        seen.add(key)
        proposals.append({"id": f"R{i}", "left": key[0], "right": key[1]})
    payload = {"schema": "cross-book-relation-review-v1", "topic_bundle": source,
               "pairs": proposals, "relation_vocabulary": list(RELATIONS),
               "rubric": "contradiction_requires_same_subject_conditions_and_scope",
               "scope": "proposed_symmetric_claim_pairs_only"}
    return {**payload, "digest": _digest(payload)}


def _labels(review, bundle):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid cross-book relation declaration")
    name = review["reviewer_id"]
    if (not isinstance(name, str) or not name.strip() or name != name.strip()
            or len(name) > 128 or any(ord(c) < 32 for c in name) or not _identity(name)):
        raise ValueError("Invalid cross-book relation reviewer")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale cross-book relation digest")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != {p["id"] for p in bundle["pairs"]}
            or any(not isinstance(v, str) or v not in RELATIONS for v in labels.values())):
        raise ValueError("Incomplete or invalid cross-book relation labels")
    return _identity(name), labels


def compare_cross_book_relations(entries, topics, pairs, claim_reviews, topic_reviews, relation_reviews,
                                 *, profile="standard", risk_policy="fidelity_v3"):
    """Rebuild the reviewed topic map. Only eligible same-topic pairs can enter.

    No relation is inferred from co-occurrence, and missing/uncertain pairs
    cannot be counted as agreement or disagreement. No transitive edges.
    """
    bundle = prepare_cross_book_relations(entries, topics, pairs, profile=profile, risk_policy=risk_policy)
    if not isinstance(relation_reviews, (list, tuple)) or len(relation_reviews) != 2:
        raise ValueError("Exactly two cross-book relation reviews required")
    ra, a = _labels(relation_reviews[0], bundle)
    rb, b = _labels(relation_reviews[1], bundle)
    if ra == rb:
        raise ValueError("Distinct relation reviewer declarations required")
    result = compare_reviewed_works(entries, topics, claim_reviews, topic_reviews,
                                    profile=profile, risk_policy=risk_policy)
    if result["bundle_digest"] != bundle["topic_bundle"]["digest"]:
        raise ValueError("Cross-book relation topic bundle mismatch")
    nodes = {row["qualified_id"]: topic["id"] for topic in result["topics"] for row in topic["claims"]}
    if len(nodes) != result["included_claims"]:
        raise ValueError("Cross-book relation node accounting mismatch")
    edges, ledger = [], []
    for pair in bundle["pairs"]:
        left, right = pair["left"], pair["right"]
        label = a[pair["id"]] if a[pair["id"]] == b[pair["id"]] and a[pair["id"]] != "uncertain" else None
        missing = sorted({left, right} - set(nodes))
        if missing:
            status = "endpoint_not_included"
        elif nodes[left] != nodes[right]:
            status = "different_reviewed_topics"
        elif label is None:
            status = "unresolved_relation"
        elif label == "none":
            status = "no_relation_declared"
        else:
            status = "included"
            edges.append({**pair, "topic_id": nodes[left], "relation": label})
        ledger.append({**pair, "status": status, "agreed_relation": label,
                       "missing_endpoint_ids": missing})
    statuses = ("included", "endpoint_not_included", "different_reviewed_topics",
                "unresolved_relation", "no_relation_declared")
    counts = {s: sum(row["status"] == s for row in ledger) for s in statuses}
    if sum(counts.values()) != len(bundle["pairs"]) or counts["included"] != len(edges):
        raise RuntimeError("Incomplete cross-book relation accounting")
    payload = {"schema": "cross-book-reviewed-relations-v1",
               "bundle_digest": bundle["digest"], "topic_map_audit_digest": result["audit_digest"],
               "relation_review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": relation_reviews}),
               "profile": profile, "risk_policy": risk_policy, "topic_map": result,
               "edges": edges, "pair_ledger": ledger, "pair_status_counts": counts,
               "proposed_pair_count": len(ledger), "edge_count": len(edges),
               "relation_counts": {label: sum(e["relation"] == label for e in edges)
                                   for label in RELATIONS if label not in ("none", "uncertain")},
               "all_possible_pairs_reviewed": False, "semantic_verified": False,
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
