"""Persistent normalized graph projection, validated on every session open."""
import json
from contextlib import closing

from src.books.book_graph_index import IndexedGraphSession
from src.books.book_graph_store import GraphStore, _serialize
from src.books.book_knowledge_graph import build_book_graph


def _rows(graph):
    return (
        {n["id"]: (n["work_id"], n["edition"], json.dumps(n)) for n in graph["nodes"]},
        {i: (e["source"], e["target"], json.dumps(e)) for i, e in enumerate(graph["edges"])},
        {(c["phrase"], h["claim_id"]) for c in graph["concept_index"] for h in c["hits"]},
    )


class PersistentGraphStore(GraphStore):
    """Opt-in projection updated atomically with the source snapshot."""

    def __init__(self, path):
        super().__init__(path)
        with closing(self._connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS graph_nodes (
                    slot TEXT, id TEXT, work TEXT, edition TEXT, payload TEXT,
                    PRIMARY KEY(slot,id));
                CREATE TABLE IF NOT EXISTS graph_edges (
                    slot TEXT, ordinal INTEGER, a TEXT, b TEXT, payload TEXT,
                    PRIMARY KEY(slot,ordinal));
                CREATE TABLE IF NOT EXISTS graph_hits (
                    slot TEXT, phrase TEXT, id TEXT, PRIMARY KEY(slot,phrase,id));
                CREATE INDEX IF NOT EXISTS graph_edge_a ON graph_edges(slot,a);
                CREATE INDEX IF NOT EXISTS graph_edge_b ON graph_edges(slot,b);
            """)

    @staticmethod
    def _read_rows(db, slot):
        return (
            {r[0]: tuple(r[1:]) for r in db.execute(
                "SELECT id,work,edition,payload FROM graph_nodes WHERE slot=?", (slot,))},
            {r[0]: tuple(r[1:]) for r in db.execute(
                "SELECT ordinal,a,b,payload FROM graph_edges WHERE slot=?", (slot,))},
            set(db.execute("SELECT phrase,id FROM graph_hits WHERE slot=?", (slot,))),
        )

    def save(self, slot, entries, concepts, envelope, *, expected_digest=None,
             profile="standard", risk_policy="fidelity_v3"):
        self._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        nodes, edges, hits = _rows(graph)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT digest FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if (row[0] if row else None) != expected_digest:
                raise ValueError("Graph snapshot revision conflict")
            old_nodes, old_edges, old_hits = self._read_rows(db, slot)
            db.executemany("DELETE FROM graph_nodes WHERE slot=? AND id=?",
                           [(slot, k) for k in old_nodes.keys() - nodes.keys()])
            db.executemany("INSERT OR REPLACE INTO graph_nodes VALUES (?,?,?,?,?)",
                           [(slot, k, *v) for k, v in nodes.items() if old_nodes.get(k) != v])
            db.executemany("DELETE FROM graph_edges WHERE slot=? AND ordinal=?",
                           [(slot, k) for k in old_edges.keys() - edges.keys()])
            db.executemany("INSERT OR REPLACE INTO graph_edges VALUES (?,?,?,?,?)",
                           [(slot, k, *v) for k, v in edges.items() if old_edges.get(k) != v])
            db.executemany("DELETE FROM graph_hits WHERE slot=? AND phrase=? AND id=?",
                           [(slot, *k) for k in old_hits - hits])
            db.executemany("INSERT INTO graph_hits VALUES (?,?,?)",
                           [(slot, *k) for k in hits - old_hits])
            db.execute("INSERT INTO snapshots VALUES (?,?,?) ON CONFLICT(slot) DO UPDATE "
                       "SET digest=excluded.digest,payload=excluded.payload",
                       (slot, graph["audit_digest"], payload))
            if self._read_rows(db, slot) != (nodes, edges, hits):
                raise ValueError("Graph projection write mismatch")
        return graph["audit_digest"]

    def load(self, slot, entries, concepts, envelope, *, profile="standard",
             risk_policy="fidelity_v3"):
        self._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            row = db.execute("SELECT digest,payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if row is None:
                raise KeyError(slot)
            if row != (graph["audit_digest"], payload) or self._read_rows(db, slot) != _rows(graph):
                raise ValueError("Graph snapshot or projection stale or corrupt")
        return graph

    def open_session(self, slot, entries, concepts, envelope, **options):
        # Revalidate persistent projection first. The existing point-in-time
        # session builds its own in-memory index; no disk-query speed claim.
        return IndexedGraphSession(self, slot, entries, concepts, envelope, **options)
