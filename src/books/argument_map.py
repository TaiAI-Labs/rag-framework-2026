"""Private reviewed argument graph and literal concept index.

Relations are operator-proposed, independently declared, and not inferred.
A missing edge is not evidence that no relationship exists in the book.
"""
import re
import unicodedata

from src.books.claim_review_protocol import _digest
from src.books.critical_review import assemble_critical_review, prepare_critical_review

RELATIONS = ("supports", "challenges", "qualifies", "elaborates", "none", "uncertain")
MAX_PAIRS = 256
MAX_CONCEPTS = 64


def prepare_argument_map(chapters, report, work, pairs, concepts):
    """Freeze directed pair proposals and literal phrases before review."""
    critical = prepare_critical_review(chapters, report, work)
    ids = {row["id"] for c in critical["claim_bundle"]["chapters"] for row in c["claims"]}
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= MAX_PAIRS:
        raise ValueError("Invalid argument pair budget")
    seen = set()
    proposals = []
    for i, pair in enumerate(pairs, 1):
        if not isinstance(pair, dict) or set(pair) != {"source", "target"}:
            raise ValueError("Invalid argument pair")
        source, target = pair["source"], pair["target"]
        if (not isinstance(source, str) or not isinstance(target, str)
                or source not in ids or target not in ids or source == target
                or (source, target) in seen):
            raise ValueError("Unknown, self or duplicate argument pair")
        seen.add((source, target))
        proposals.append({"id": f"R{i}", "source": source, "target": target})
    if not isinstance(concepts, list) or len(concepts) > MAX_CONCEPTS:
        raise ValueError("Invalid concept budget")
    normalized = set()
    for phrase in concepts:
        if (not isinstance(phrase, str) or not 1 <= len(phrase) <= 80
                or phrase != phrase.strip() or not any(c.isalnum() for c in phrase)
                or any(unicodedata.category(c).startswith("C") for c in phrase)):
            raise ValueError("Invalid concept phrase")
        key = unicodedata.normalize("NFKC", phrase).casefold()
        if key in normalized:
            raise ValueError("Duplicate concept phrase")
        normalized.add(key)
    payload = {"schema": "book-argument-map-review-v1",
               "critical_bundle": critical, "pairs": proposals, "concepts": list(concepts),
               "relation_vocabulary": list(RELATIONS),
               "scope": "proposed_pairs_and_literal_concepts_only"}
    return {**payload, "digest": _digest(payload)}


def _labels(review, bundle):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid relation review")
    reviewer = review["reviewer_id"]
    if (not isinstance(reviewer, str) or not reviewer.strip()
            or reviewer != reviewer.strip() or len(reviewer) > 128
            or any(unicodedata.category(c).startswith("C") for c in reviewer)):
        raise ValueError("Invalid relation reviewer declaration")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale relation review bundle")
    labels = review["labels"]
    ids = {p["id"] for p in bundle["pairs"]}
    if (not isinstance(labels, dict) or set(labels) != ids
            or any(not isinstance(v, str) or v not in RELATIONS for v in labels.values())):
        raise ValueError("Incomplete or invalid relation labels")
    return unicodedata.normalize("NFKC", reviewer).casefold(), labels


def _literal_hits(nodes, phrases):
    """Exact, case-sensitive whole-phrase occurrences in included claims only.

    Offsets address the original claim text, not the book source. Citations
    remain separate; a phrase occurrence is not semantic concept grounding.
    """
    results = []
    for phrase in phrases:
        pattern = re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)")
        hits = [{"claim_id": row["id"], "start": match.start(), "end": match.end()}
                for row in nodes for match in pattern.finditer(row["text"])]
        results.append({"phrase": phrase, "hits": hits,
                        "claim_count": len({hit["claim_id"] for hit in hits})})
    return results


def build_argument_map(chapters, report, work, claim_reviews, role_reviews,
                       pairs, concepts, relation_reviews, *,
                       profile="standard", risk_policy="fidelity_v3"):
    """Rebuild reviewed outline; admit only agreed edges with included endpoints."""
    bundle = prepare_argument_map(chapters, report, work, pairs, concepts)
    if not isinstance(relation_reviews, (list, tuple)) or len(relation_reviews) != 2:
        raise ValueError("Exactly two relation reviews required")
    ra, a = _labels(relation_reviews[0], bundle)
    rb, b = _labels(relation_reviews[1], bundle)
    if ra == rb:
        raise ValueError("Distinct relation reviewer declarations required")
    outline = assemble_critical_review(chapters, report, work, claim_reviews, role_reviews,
                                       profile=profile, risk_policy=risk_policy)
    if outline["role_bundle_digest"] != bundle["critical_bundle"]["digest"]:
        raise ValueError("Argument map role bundle mismatch")
    nodes = [{**row, "role": section["role"]}
             for section in outline["sections"] for row in section["claims"]]
    included = {row["id"] for row in nodes}
    if len(included) != len(nodes) or len(nodes) != outline["included_claims"]:
        raise ValueError("Invalid argument map nodes")
    edges, ledger = [], []
    for pair in bundle["pairs"]:
        key = pair["id"]
        agreed = a[key] if a[key] == b[key] and a[key] != "uncertain" else None
        missing = sorted({pair["source"], pair["target"]} - included)
        if missing:
            status = "endpoint_not_in_outline"
        elif agreed is None:
            status = "unresolved_relation"
        elif agreed == "none":
            status = "no_relation_declared"
        else:
            status = "included"
            edges.append({**pair, "relation": agreed})
        ledger.append({**pair, "agreed_relation": agreed, "status": status,
                       "missing_endpoint_ids": missing})
    counts = {status: sum(row["status"] == status for row in ledger)
              for status in ("included", "endpoint_not_in_outline",
                             "unresolved_relation", "no_relation_declared")}
    if sum(counts.values()) != len(bundle["pairs"]) or counts["included"] != len(edges):
        raise RuntimeError("Incomplete argument map accounting")
    connected = {edge[field] for edge in edges for field in ("source", "target")}
    payload = {"schema": "book-reviewed-argument-map-v1", "work_id": work["work_id"],
               "review_bundle_digest": bundle["digest"], "outline_audit_digest": outline["audit_digest"],
               "relation_review_digest": _digest({"bundle_digest": bundle["digest"],
                                                  "reviews": relation_reviews}),
               "profile": profile, "risk_policy": risk_policy,
               "original_claim_count": outline["claim_count"], "node_count": len(nodes),
               "edge_count": len(edges), "proposed_pair_count": len(ledger),
               "pair_status_counts": counts, "nodes": nodes, "edges": edges, "pair_ledger": ledger,
               "isolated_node_ids": sorted(included - connected),
               "concept_index": _literal_hits(nodes, bundle["concepts"]),
               "role_unresolved_selected_ids": outline["role_unresolved_selected_ids"],
               "risk_or_review_excluded_claims": outline["risk_or_review_excluded_claims"],
               "budget_omitted_ids": outline["budget_omitted_ids"],
               "scope": "reviewed_proposed_relations_and_literal_phrase_index_only",
               "all_possible_pairs_reviewed": False, "semantic_verified": False,
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
