"""Source-bound entity/attribute proposals with independent human review.

Offsets refer to exact reviewed claim text, not the original book. Original
book citations remain attached separately. No entity resolution or inference.
"""
import unicodedata

from src.books.claim_review_protocol import _digest
from src.books.cross_book_review import _identity, compare_reviewed_works

MAX_BINDINGS = 256
ROLES = ("entity", "attribute", "condition", "scope")
LABELS = ("supported", "rejected", "uncertain")


def prepare_entity_bindings(entries, topics, claim_reviews, topic_reviews, proposals,
                            *, profile="standard", risk_policy="fidelity_v3"):
    """Freeze reviewed source and literal spans before binding declarations."""
    reviewed = compare_reviewed_works(entries, topics, claim_reviews, topic_reviews,
                                      profile=profile, risk_policy=risk_policy)
    nodes = {row["qualified_id"]: row for topic in reviewed["topics"] for row in topic["claims"]}
    if not isinstance(proposals, list) or not 1 <= len(proposals) <= MAX_BINDINGS:
        raise ValueError("Invalid binding budget")
    bindings, seen = [], set()
    for i, proposal in enumerate(proposals, 1):
        if not isinstance(proposal, dict) or set(proposal) != {"claim_id", "spans"}:
            raise ValueError("Invalid binding proposal")
        key, spans = proposal["claim_id"], proposal["spans"]
        if not isinstance(key, str) or key not in nodes:
            raise ValueError("Binding endpoint is not an included claim")
        if (not isinstance(spans, dict) or not {"entity", "attribute"} <= set(spans)
                or not set(spans) <= set(ROLES)):
            raise ValueError("Invalid binding roles")
        text = nodes[key]["text"]
        normalized = {}
        occupied = []
        for role in ROLES:
            if role not in spans:
                continue
            span = spans[role]
            if not isinstance(span, dict) or set(span) != {"start", "end"}:
                raise ValueError("Invalid binding span")
            start, end = span["start"], span["end"]
            if (type(start) is not int or type(end) is not int
                    or not 0 <= start < end <= len(text) or end - start > 512):
                raise ValueError("Invalid binding offsets")
            literal = text[start:end]
            if not literal.strip() or not any(c.isalnum() for c in literal):
                raise ValueError("Empty binding literal")
            if any(start < b and a < end for a, b in occupied):
                raise ValueError("Overlapping binding spans")
            occupied.append((start, end))
            normalized[role] = {"start": start, "end": end, "text": literal}
        signature = (key, tuple((role, s["start"], s["end"]) for role, s in normalized.items()))
        if signature in seen:
            raise ValueError("Duplicate binding")
        seen.add(signature)
        bindings.append({"id": f"B{i}", "claim_id": key, "spans": normalized})
    payload = {"schema": "entity-attribute-binding-review-v1",
               "topic_map": reviewed, "bindings": bindings, "labels": list(LABELS),
               "offset_scope": "original_reviewed_claim_text"}
    return {**payload, "digest": _digest(payload)}


def _declaration(review, bundle):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid binding declaration")
    name = review["reviewer_id"]
    if (not isinstance(name, str) or not name.strip() or name != name.strip()
            or len(name) > 128 or any(unicodedata.category(c).startswith("C") for c in name)):
        raise ValueError("Invalid binding reviewer")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale binding review")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != {b["id"] for b in bundle["bindings"]}
            or any(not isinstance(v, str) or v not in LABELS for v in labels.values())):
        raise ValueError("Incomplete binding labels")
    return _identity(name), labels


def assemble_entity_bindings(entries, topics, claim_reviews, topic_reviews, proposals,
                             binding_reviews, *, profile="standard", risk_policy="fidelity_v3"):
    bundle = prepare_entity_bindings(entries, topics, claim_reviews, topic_reviews, proposals,
                                     profile=profile, risk_policy=risk_policy)
    if not isinstance(binding_reviews, (list, tuple)) or len(binding_reviews) != 2:
        raise ValueError("Exactly two binding reviews required")
    ra, a = _declaration(binding_reviews[0], bundle)
    rb, b = _declaration(binding_reviews[1], bundle)
    if ra == rb:
        raise ValueError("Distinct binding reviewers required")
    ledger, included = [], []
    for row in bundle["bindings"]:
        key = row["id"]
        if a[key] == b[key] == "supported":
            status = "included"
            included.append(row)
        elif a[key] == b[key] == "rejected":
            status = "rejected"
        else:
            status = "unresolved"
        ledger.append({"id": key, "status": status})
    payload = {"schema": "entity-attribute-reviewed-bindings-v1",
               "bundle_digest": bundle["digest"], "topic_map": bundle["topic_map"],
               "review_digest": _digest({"bundle": bundle["digest"], "reviews": binding_reviews}),
               "bindings": included, "ledger": ledger,
               "counts": {s: sum(r["status"] == s for r in ledger)
                          for s in ("included", "rejected", "unresolved")},
               "entity_resolution_verified": False, "semantic_verified": False,
               "reviewer_independence_verified": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
