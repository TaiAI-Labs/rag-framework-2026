"""Direct persistent graph queries within a validated read transaction.

A session holds a SQLite read snapshot and can block writers in DELETE journal
mode. Close promptly. Trusted private directory and authorized sources required.
"""
import json

from src.books.book_graph_persistent_index import PersistentGraphStore, _rows
from src.books.book_graph_store import _serialize
from src.books.book_knowledge_graph import build_book_graph


class DiskGraphSession:
    def __init__(self, store, slot, entries, concepts, envelope, *,
                 profile="standard", risk_policy="fidelity_v3"):
        if not isinstance(store, PersistentGraphStore):
            raise TypeError("PersistentGraphStore required")
        store._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        self.digest = graph["audit_digest"]
        self.concepts = frozenset(c["phrase"] for c in graph["concept_index"])
        self._slot = slot
        self._db = store._connect()
        try:
            self._db.execute("PRAGMA query_only=ON")
            self._db.execute("BEGIN")
            row = self._db.execute("SELECT digest,payload FROM snapshots WHERE slot=?",
                                   (slot,)).fetchone()
            if row is None:
                raise KeyError(slot)
            if row != (self.digest, payload) or store._read_rows(self._db, slot) != _rows(graph):
                raise ValueError("Graph snapshot or projection stale or corrupt")
        except Exception:
            self._db.close()
            raise

    def close(self):
        self._db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def retrieve(self, *, phrase, work_id=None, edition=None, depth=1, limit=32):
        if type(depth) is not int or not 0 <= depth <= 3:
            raise ValueError("Invalid graph depth")
        if type(limit) is not int or not 1 <= limit <= 128:
            raise ValueError("Invalid graph result limit")
        if not isinstance(phrase, str) or phrase not in self.concepts:
            raise ValueError("Unknown exact concept phrase")
        if work_id is not None and not isinstance(work_id, str):
            raise ValueError("Invalid work filter")
        if edition is not None and not isinstance(edition, str):
            raise ValueError("Invalid edition filter")
        db, slot = self._db, self._slot
        params = (work_id, work_id, edition, edition)
        seeds = [r[0] for r in db.execute(
            "SELECT n.id FROM graph_hits h JOIN graph_nodes n ON n.slot=h.slot AND n.id=h.id "
            "WHERE h.slot=? AND h.phrase=? AND "
            "(? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?) ORDER BY n.id",
            (slot, phrase, *params))]
        seen, ordered, frontier = set(seeds), list(seeds), seeds
        for _ in range(depth):
            following = set()
            for node in frontier:
                for row in db.execute(
                    "SELECT n.id FROM graph_edges e JOIN graph_nodes n ON n.slot=e.slot AND n.id=e.b "
                    "WHERE e.slot=? AND e.a=? AND "
                    "(? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?)"
                    " UNION SELECT n.id FROM graph_edges e JOIN graph_nodes n ON n.slot=e.slot AND n.id=e.a "
                    "WHERE e.slot=? AND e.b=? AND "
                    "(? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?)",
                    (slot, node, *params, slot, node, *params)):
                    following.add(row[0])
            frontier = sorted(following - seen)
            seen.update(frontier)
            ordered.extend(frontier)
        selected = ordered[:limit]
        nodes = [json.loads(db.execute("SELECT payload FROM graph_nodes WHERE slot=? AND id=?",
                                       (slot, k)).fetchone()[0]) for k in selected]
        # Fixed SQL avoids dynamic query construction; the graph is bounded.
        selected_set = set(selected)
        edges = [json.loads(payload) for a, b, payload in db.execute(
            "SELECT a,b,payload FROM graph_edges WHERE slot=? ORDER BY ordinal", (slot,))
                 if a in selected_set and b in selected_set]
        return {"audit_digest": self.digest, "nodes": nodes, "edges": edges,
                "omitted_node_count": len(ordered) - len(selected),
                "scope": "literal_concept_and_reviewed_edge_navigation",
                "semantic_verified": False, "production_approved": False}
