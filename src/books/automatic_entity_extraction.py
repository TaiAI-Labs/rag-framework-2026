"""Conservative Vietnamese literal binding proposal pilot, not semantic parsing."""
import re

from src.books.claim_review_protocol import _digest
from src.books.cross_book_review import compare_reviewed_works
from src.books.entity_attribute_binding import MAX_BINDINGS, prepare_entity_bindings

# Narrow grammar deliberately abstains from unsupported constructions.
_PREDICATE = re.compile(r"\s+(?:cần|phải|nên|có thể|không nên|không được)\s+", re.IGNORECASE)
_CONDITION = re.compile(r"\s+(?:nếu|khi)\s+", re.IGNORECASE)
_COMPLEX = re.compile(r"[,;:!?\n]|\b(?:và|hoặc|nhưng|tuy nhiên)\b", re.IGNORECASE)


def literal_proposal(text):
    """Return exact offsets for a simple modal clause, or abstain."""
    if not isinstance(text, str) or not text or len(text) > 1600:
        return None
    end = len(text.rstrip())
    if end and text[end - 1] == ".":
        end -= 1
    body = text[:end]
    if ("." in body or _COMPLEX.search(body)
            or re.match(r"\s*(?:nếu|khi)\b", body, re.IGNORECASE)):
        return None
    predicates = list(_PREDICATE.finditer(body))
    if len(predicates) != 1:
        return None
    p = predicates[0]
    conditions = list(_CONDITION.finditer(body))
    if len(conditions) > 1 or (conditions and conditions[0].start() < p.end()):
        return None
    a_end = conditions[0].start() if conditions else end
    spans = {"entity": {"start": 0, "end": p.start()},
             "attribute": {"start": p.start() + len(p.group()) - len(p.group().lstrip()),
                           "end": a_end}}
    if conditions:
        spans["condition"] = {"start": conditions[0].end(), "end": end}
    for span in spans.values():
        start, stop = span["start"], span["end"]
        while start < stop and text[start].isspace():
            start += 1
        while stop > start and text[stop - 1].isspace():
            stop -= 1
        if not 1 <= stop - start <= 512 or not any(c.isalnum() for c in text[start:stop]):
            return None
        span.update(start=start, end=stop)
    return spans


def propose_entity_bindings(entries, topics, claim_reviews, topic_reviews,
                            *, profile="standard", risk_policy="fidelity_v3", limit=MAX_BINDINGS):
    """Only propose from included claims; preserve full abstention ledger."""
    if type(limit) is not int or not 1 <= limit <= MAX_BINDINGS:
        raise ValueError("Invalid proposal limit")
    options = {"profile": profile, "risk_policy": risk_policy}
    reviewed = compare_reviewed_works(entries, topics, claim_reviews, topic_reviews, **options)
    proposals, ledger = [], []
    rows = sorted((r for t in reviewed["topics"] for r in t["claims"]),
                  key=lambda r: r["qualified_id"])
    for row in rows:
        key = row["qualified_id"]
        spans = literal_proposal(row["text"])
        if spans is None:
            status = "abstained"
        elif len(proposals) >= limit:
            status = "budget_omitted"
        else:
            proposals.append({"claim_id": key, "spans": spans})
            status = "proposed"
        ledger.append({"claim_id": key, "status": status})
    bundle = (prepare_entity_bindings(entries, topics, claim_reviews, topic_reviews,
                                      proposals, **options) if proposals else None)
    payload = {"schema": "automatic-entity-proposals-v1",
               "topic_map_audit_digest": reviewed["audit_digest"],
               "proposals": proposals, "ledger": ledger,
               "binding_bundle_digest": bundle["digest"] if bundle else None,
               "semantic_verified": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
