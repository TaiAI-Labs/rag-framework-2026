"""Bounded cross-book candidate retrieval, not relation classification."""
import math
from itertools import combinations

from src.books.claim_review_protocol import _digest
from src.books.cross_book_relations import MAX_PAIRS
from src.books.cross_book_review import compare_reviewed_works


def propose_semantic_pairs(entries, topics, claim_reviews, topic_reviews, embed,
                           *, model_id, profile="standard", risk_policy="fidelity_v3",
                           min_similarity=0.65, limit=MAX_PAIRS):
    """Rank eligible same-topic cross-work claims with an injected local encoder.

    Scores are cosine similarities, not probabilities or evidence of agreement.
    The existing independent relation protocol remains mandatory.
    """
    if not isinstance(model_id, str) or not model_id.strip() or len(model_id) > 256:
        raise ValueError("Invalid encoder identity")
    if type(limit) is not int or not 1 <= limit <= MAX_PAIRS:
        raise ValueError("Invalid candidate limit")
    if (type(min_similarity) not in (int, float)
            or not math.isfinite(min_similarity) or not 0 <= min_similarity <= 1):
        raise ValueError("Invalid similarity threshold")
    reviewed = compare_reviewed_works(entries, topics, claim_reviews, topic_reviews,
                                      profile=profile, risk_policy=risk_policy)
    rows = sorted((row for topic in reviewed["topics"] for row in topic["claims"]),
                  key=lambda row: row["qualified_id"])
    vectors = {}
    dimension = None
    for row in rows:
        raw = list(embed(row["text"]))
        if not 1 <= len(raw) <= 4096 or any(
                type(v) not in (int, float) or not math.isfinite(v) for v in raw):
            raise ValueError("Invalid embedding")
        if dimension is None:
            dimension = len(raw)
        if len(raw) != dimension:
            raise ValueError("Inconsistent embedding dimensions")
        norm = math.hypot(*raw)
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Invalid embedding norm")
        vectors[row["qualified_id"]] = [v / norm for v in raw]
    candidates = []
    considered = 0
    for topic in reviewed["topics"]:
        for a, b in combinations(topic["claims"], 2):
            if a["namespace"] == b["namespace"]:
                continue
            left, right = sorted((a["qualified_id"], b["qualified_id"]))
            considered += 1
            score = max(-1.0, min(1.0, math.fsum(
                x * y for x, y in zip(vectors[left], vectors[right], strict=True))))
            if score >= min_similarity:
                candidates.append({"left": left, "right": right, "similarity": score})
    candidates.sort(key=lambda row: (-row["similarity"], row["left"], row["right"]))
    selected = candidates[:limit]
    payload = {"schema": "cross-book-semantic-candidates-v1",
               "topic_map_audit_digest": reviewed["audit_digest"],
               "model_id": model_id, "min_similarity": min_similarity, "limit": limit,
               "eligible_pair_count": considered, "above_threshold_count": len(candidates),
               "omitted_by_limit": len(candidates) - len(selected),
               "candidates": selected,
               "pairs": [{"left": row["left"], "right": row["right"]} for row in selected],
               "semantic_verified": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
