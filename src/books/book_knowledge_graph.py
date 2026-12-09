"""Private multi-work reviewed graph, with literal shared-concept navigation.

Never infer cross-work entailment from phrase matches. Rebuild every graph
from original source and frozen declarations; do not trust serialized graphs.
"""
from src.books.argument_map import (
    _labels as relation_labels, build_argument_map, prepare_argument_map,
)
from src.books.claim_review_protocol import RISK_POLICIES, _digest, evaluate_claim_review
from src.books.critical_review import _role_labels
from src.books.cross_book_review import (
    MAX_CLAIMS, MAX_SOURCE_CHARS, MAX_TOTAL_WORDS, MAX_WORKS, _identity,
)
from src.books.synthesis import PROFILES

MAX_SUITE_PAIRS = 512


def prepare_book_graph(entries, concepts, *, profile="standard", risk_policy="fidelity_v3"):
    """Freeze all work bundles, common phrases, pair proposals and budgets."""
    if not isinstance(entries, (list, tuple)) or not 2 <= len(entries) <= MAX_WORKS:
        raise ValueError("Book graph requires two to eight works")
    if (not isinstance(profile, str) or profile not in PROFILES
            or len(entries) * PROFILES[profile] > MAX_TOTAL_WORDS):
        raise ValueError("Book graph aggregate profile budget exceeded")
    if not isinstance(risk_policy, str) or risk_policy not in RISK_POLICIES:
        raise ValueError("Invalid book graph risk policy")
    if not isinstance(concepts, list) or not concepts:
        raise ValueError("Book graph requires common concept phrases")
    works = []
    identities, titles, hashes = set(), set(), set()
    chars = claims = pairs = 0
    for n, entry in enumerate(entries, 1):
        if not isinstance(entry, dict) or set(entry) != {"work", "chapters", "report", "pairs"}:
            raise ValueError("Invalid graph source record")
        if len(entry["chapters"]) > 16:
            raise ValueError("Book graph chapter budget exceeded")
        chars += sum(len(c.text) for c in entry["chapters"])
        if chars > MAX_SOURCE_CHARS:
            raise ValueError("Book graph source budget exceeded")
        bundle = prepare_argument_map(entry["chapters"], entry["report"], entry["work"],
                                      entry["pairs"], concepts)
        source = bundle["critical_bundle"]["claim_bundle"]
        work = source["work"]
        key, title = _identity(work["work_id"]), _identity(work["title"])
        if not key or not title or key in identities or title in titles:
            raise ValueError("Duplicate graph work identity or title")
        identities.add(key)
        titles.add(title)
        for chapter in source["chapters"]:
            fingerprint = chapter["source_sha256"]
            if fingerprint in hashes:
                raise ValueError("Duplicate exact chapter source across graph")
            hashes.add(fingerprint)
            claims += len(chapter["claims"])
        pairs += len(bundle["pairs"])
        if claims > MAX_CLAIMS or pairs > MAX_SUITE_PAIRS:
            raise ValueError("Book graph aggregate claim or pair budget exceeded")
        works.append({"namespace": f"W{n}", "bundle": bundle})
    payload = {"schema": "book-knowledge-graph-review-v1", "works": works,
               "concepts": list(concepts), "profile": profile, "risk_policy": risk_policy,
               "counts": {"works": len(works), "claims": claims, "pairs": pairs,
                          "source_chars": chars},
               "scope": "within_work_reviewed_relations_and_shared_literal_phrases"}
    return {**payload, "digest": _digest(payload)}


def _preflight(entries, bundle, envelope):
    """Validate every work's declarations before constructing any graph."""
    if (not isinstance(envelope, dict) or set(envelope) != {"suite_digest", "reviews"}
            or envelope["suite_digest"] != bundle["digest"]):
        raise ValueError("Stale or invalid graph review envelope")
    reviews = envelope["reviews"]
    expected = {entry["work"]["work_id"] for entry in entries}
    if not isinstance(reviews, dict) or set(reviews) != expected:
        raise ValueError("Incomplete graph work reviews")
    plan = []
    for entry, frozen in zip(entries, bundle["works"], strict=True):
        row = reviews[entry["work"]["work_id"]]
        if not isinstance(row, dict) or set(row) != {"claims", "roles", "relations"}:
            raise ValueError("Invalid graph work review")
        if any(not isinstance(row[k], list) or len(row[k]) != 2 for k in row):
            raise ValueError("Two declarations per graph review type required")
        evaluate_claim_review(entry["chapters"], entry["report"], entry["work"], row["claims"])
        graph_bundle = frozen["bundle"]
        critical = graph_bundle["critical_bundle"]
        ids = {c["id"] for ch in critical["claim_bundle"]["chapters"] for c in ch["claims"]}
        ra, _ = _role_labels(row["roles"][0], critical, ids)
        rb, _ = _role_labels(row["roles"][1], critical, ids)
        ea, _ = relation_labels(row["relations"][0], graph_bundle)
        eb, _ = relation_labels(row["relations"][1], graph_bundle)
        if ra == rb or ea == eb:
            raise ValueError("Distinct graph reviewer declarations required")
        plan.append(row)
    return plan


def build_book_graph(entries, concepts, envelope, *, profile="standard", risk_policy="fidelity_v3"):
    """Build namespaced graph with exact citations and bounded phrase links."""
    bundle = prepare_book_graph(entries, concepts, profile=profile, risk_policy=risk_policy)
    plan = _preflight(entries, bundle, envelope)
    nodes, edges, ledger, works = [], [], [], []
    phrase_hits = {phrase: [] for phrase in concepts}
    for entry, frozen, review in zip(entries, bundle["works"], plan, strict=True):
        namespace = frozen["namespace"]
        def q(key):
            return namespace + "." + key
        graph = build_argument_map(entry["chapters"], entry["report"], entry["work"],
                                   review["claims"], review["roles"], entry["pairs"], concepts,
                                   review["relations"], profile=profile, risk_policy=risk_policy)
        if graph["review_bundle_digest"] != frozen["bundle"]["digest"]:
            raise ValueError("Book graph bundle mismatch")
        work = frozen["bundle"]["critical_bundle"]["claim_bundle"]["work"]
        known = {row["id"]: row for row in graph["nodes"]}
        if len(known) != graph["node_count"]:
            raise ValueError("Duplicate graph node")
        for node in graph["nodes"]:
            nodes.append({**node, "id": q(node["id"]), "local_claim_id": node["id"],
                          "namespace": namespace, "work_id": work["work_id"],
                          "edition": work["edition"]})
        for edge in graph["edges"]:
            if edge["source"] not in known or edge["target"] not in known:
                raise ValueError("Graph edge endpoint missing")
            edges.append({**edge, "id": q(edge["id"]), "source": q(edge["source"]),
                          "target": q(edge["target"]), "namespace": namespace})
        for row in graph["pair_ledger"]:
            ledger.append({**row, "id": q(row["id"]), "source": q(row["source"]),
                           "target": q(row["target"]),
                           "missing_endpoint_ids": [q(k) for k in row["missing_endpoint_ids"]]})
        if [c["phrase"] for c in graph["concept_index"]] != concepts:
            raise ValueError("Graph concept vocabulary mismatch")
        for concept in graph["concept_index"]:
            phrase = concept["phrase"]
            for hit in concept["hits"]:
                key = hit["claim_id"]
                if key not in known or known[key]["text"][hit["start"]:hit["end"]] != phrase:
                    raise ValueError("Graph concept offset mismatch")
                phrase_hits[phrase].append({**hit, "claim_id": q(key), "namespace": namespace})
        omitted = {"risk_or_review_excluded_ids": [q(row["id"])
                    for row in graph["risk_or_review_excluded_claims"]],
                   "budget_omitted_ids": [q(k) for k in graph["budget_omitted_ids"]],
                   "role_unresolved_selected_ids": [q(k) for k in graph["role_unresolved_selected_ids"]]}
        accounted = [q(k) for k in known] + [k for group in omitted.values() for k in group]
        if (len(accounted) != graph["original_claim_count"] or len(set(accounted)) != len(accounted)):
            raise ValueError("Incomplete book graph claim accounting")
        works.append({"namespace": namespace, "work_id": work["work_id"],
                      "title": work["title"], "edition": work["edition"],
                      "graph_digest": graph["audit_digest"],
                      "claim_count": graph["original_claim_count"],
                      "node_count": graph["node_count"], "edge_count": graph["edge_count"],
                      "omissions": omitted})
    node_ids = {n["id"] for n in nodes}
    if (len(node_ids) != len(nodes) or len(ledger) != bundle["counts"]["pairs"]
            or sum(w["claim_count"] for w in works) != bundle["counts"]["claims"]
            or len(edges) != sum(row["status"] == "included" for row in ledger)):
        raise RuntimeError("Incomplete multi-work graph accounting")
    index = []
    for phrase, hits in phrase_hits.items():
        participants = sorted({hit["namespace"] for hit in hits})
        index.append({"phrase": phrase, "hits": hits, "participating_works": participants,
                      "shared_literal_phrase": len(participants) >= 2})
    payload = {"schema": "book-knowledge-graph-v1", "suite_digest": bundle["digest"],
               "review_digest": _digest(envelope), "profile": profile, "risk_policy": risk_policy,
               "counts": {**bundle["counts"], "nodes": len(nodes), "edges": len(edges)},
               "works": works, "nodes": nodes, "edges": edges, "pair_ledger": ledger,
               "concept_index": index,
               "scope": "private_reviewed_within_work_graph_and_literal_cross_work_index",
               "cross_work_semantic_relations_inferred": False,
               "all_possible_pairs_reviewed": False, "reviewer_independence_verified": False,
               "source_rights_verified": False, "semantic_verified": False,
               "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
