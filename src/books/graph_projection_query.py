"""Bounded point-in-time navigation of a caller-verified structural projection.

Not a source review, graph construction or semantic query API. Full snapshot
validation is deliberately retained; indexed traversal is not a memory-saving
or sublinear end-to-end read guarantee.
"""
from contextlib import closing
import json

from src.books.graph_projection_storage import _key, _prepare


def query_projection(store, slot, expected_projection, phrase, *, depth=1,
                     limit=128, work=None, edition=None):
    """Exact phrase seeds; undirected hops, breadth-first lexical ID order.

    Work/edition filters apply to every node, including seeds and intermediates.
    Count all reachable nodes within depth before limiting output. Return only
    edges whose endpoints were selected, in original projection edge order.
    """
    _key(slot)
    _key(phrase)
    if type(depth) is not int or not 0 <= depth <= 3:
        raise ValueError("Invalid graph depth")
    if type(limit) is not int or not 1 <= limit <= 128:
        raise ValueError("Invalid graph result limit")
    for value in (work, edition):
        if value is not None:
            _key(value)
    digest, payload, rows = _prepare(expected_projection)
    with closing(store._connect()) as db, db:
        db.execute("BEGIN")
        snapshot = db.execute("SELECT digest,payload FROM snapshots WHERE slot=?",
                              (slot,)).fetchone()
        if snapshot is None:
            raise KeyError(slot)
        if snapshot != (digest, payload) or store._read_rows(db, slot) != rows:
            raise ValueError("Projection stale or corrupt")
        eligible = {r[0] for r in db.execute(
            "SELECT id FROM nodes WHERE slot=? AND (? IS NULL OR work=?) "
            "AND (? IS NULL OR edition=?)", (slot, work, work, edition, edition))}
        seeds = sorted(r[0] for r in db.execute(
            "SELECT id FROM hits WHERE slot=? AND phrase=?", (slot, phrase))
                       if r[0] in eligible)
        ordered = list(seeds)
        seen = set(seeds)
        frontier = seeds
        for _ in range(depth):
            following = set()
            for node in frontier:
                following.update(r[0] for r in db.execute(
                    "SELECT b FROM edges WHERE slot=? AND a=? UNION "
                    "SELECT a FROM edges WHERE slot=? AND b=?",
                    (slot, node, slot, node)) if r[0] in eligible)
            frontier = sorted(following - seen)
            if not frontier:
                break
            ordered.extend(frontier)
            seen.update(frontier)
        chosen = ordered[:limit]
        selected = set(chosen)
        nodes = [json.loads(db.execute(
            "SELECT payload FROM nodes WHERE slot=? AND id=?",
            (slot, node)).fetchone()[0]) for node in chosen]
        edges = {}
        for node in chosen:
            for ordinal, target, data in db.execute(
                    "SELECT ordinal,b,payload FROM edges WHERE slot=? AND a=?",
                    (slot, node)):
                if target in selected:
                    edges[ordinal] = json.loads(data)
        result = {"digest": digest, "nodes": nodes,
                  "edges": [edges[k] for k in sorted(edges)],
                  "matched_seeds": len(seeds), "reachable_nodes": len(ordered),
                  "omitted_nodes": len(ordered) - len(chosen),
                  "scope": "structural_projection_only",
                  "semantic_verified": False, "production_approved": False}
    return result
