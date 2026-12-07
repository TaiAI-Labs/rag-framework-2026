"""Opt-in in-memory SQL projection of a source-revalidated graph snapshot.

A session is a point-in-time view, not a live store. No persistent index or
cross-session cache; reopen after review changes or snapshot replacement.
"""
import json
import sqlite3
from contextlib import closing

from src.books.book_graph_store import GraphStore, _serialize


class IndexedGraphSession:
    """Build once from a validated snapshot; execute bounded repeated queries."""

    def __init__(self, store, slot, entries, concepts, envelope, **options):
        if not isinstance(store, GraphStore):
            raise TypeError("GraphStore required")
        graph = store.load(slot, entries, concepts, envelope, **options)
        _serialize(graph)
        self.digest = graph["audit_digest"]
        self.concepts = frozenset(c["phrase"] for c in graph["concept_index"])
        self._db = sqlite3.connect(":memory:")
        try:
            with self._db:
                self._db.executescript("""
                    CREATE TABLE nodes (id TEXT PRIMARY KEY, work TEXT, edition TEXT, payload TEXT);
                    CREATE TABLE edges (ordinal INTEGER PRIMARY KEY, a TEXT, b TEXT, payload TEXT);
                    CREATE TABLE hits (phrase TEXT, id TEXT, PRIMARY KEY(phrase,id));
                    CREATE INDEX edge_a ON edges(a);
                    CREATE INDEX edge_b ON edges(b);
                    CREATE INDEX node_scope ON nodes(work,edition);
                """)
                self._db.executemany("INSERT INTO nodes VALUES (?,?,?,?)",
                                     [(n["id"], n["work_id"], n["edition"], json.dumps(n))
                                      for n in graph["nodes"]])
                self._db.executemany("INSERT INTO edges VALUES (?,?,?,?)",
                                     [(i, e["source"], e["target"], json.dumps(e))
                                      for i, e in enumerate(graph["edges"])])
                self._db.executemany("INSERT INTO hits VALUES (?,?)",
                                     sorted({(c["phrase"], h["claim_id"])
                                             for c in graph["concept_index"] for h in c["hits"]}))
                self._db.execute("PRAGMA query_only=ON")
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
        db = self._db
        params = (work_id, work_id, edition, edition)
        seeds = [r[0] for r in db.execute(
            "SELECT n.id FROM hits h JOIN nodes n ON n.id=h.id "
            "WHERE h.phrase=? AND (? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?) "
            "ORDER BY n.id", (phrase, *params))]
        seen = set(seeds)
        ordered = list(seeds)
        frontier = seeds
        for _ in range(depth):
            following = set()
            for node in frontier:
                for row in db.execute(
                    "SELECT n.id FROM edges e JOIN nodes n ON n.id=e.b WHERE e.a=? "
                    "AND (? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?) "
                    "UNION SELECT n.id FROM edges e JOIN nodes n ON n.id=e.a WHERE e.b=? "
                    "AND (? IS NULL OR n.work=?) AND (? IS NULL OR n.edition=?)",
                    (node, *params, node, *params)):
                    following.add(row[0])
            frontier = sorted(following - seen)
            seen.update(frontier)
            ordered.extend(frontier)
        selected = ordered[:limit]
        nodes = [json.loads(db.execute("SELECT payload FROM nodes WHERE id=?", (k,)).fetchone()[0])
                 for k in selected]
        # Each directed edge has one source; indexed probes avoid a full scan.
        # Sort by the original ordinal to preserve exact baseline ordering.
        selected_set = set(selected)
        matched = []
        for key in selected:
            with closing(db.execute(
                    "SELECT ordinal,b,payload FROM edges WHERE a=?", (key,))) as cursor:
                matched.extend((ordinal, payload) for ordinal, target, payload in cursor
                               if target in selected_set)
        edges = [json.loads(payload) for _, payload in sorted(matched)]
        return {"audit_digest": self.digest, "nodes": nodes, "edges": edges,
                "omitted_node_count": len(ordered) - len(selected),
                "scope": "literal_concept_and_reviewed_edge_navigation",
                "semantic_verified": False, "production_approved": False}
