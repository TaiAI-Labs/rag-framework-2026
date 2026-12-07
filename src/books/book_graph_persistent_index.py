"""Opt-in persistent normalized graph projection, validated against source.

Private trusted local SQLite file, same transaction for snapshot and index.
A read session holds a point-in-time read transaction and must be closed.
No encryption or cross-process authorization is provided.
"""
from contextlib import closing

from src.books.book_graph_index import IndexedGraphSession
from src.books.book_graph_store import GraphStore, _serialize
from src.books.book_knowledge_graph import build_book_graph


def _rows(graph):
    return {
        "graph_nodes": {(n["id"],): (n["work_id"], n["edition"], _serialize(n))
                        for n in graph["nodes"]},
        "graph_edges": {(e["id"],): (i, e["source"], e["target"], _serialize(e))
                        for i, e in enumerate(graph["edges"])},
        "graph_hits": {(c["phrase"], h["claim_id"]): ()
                       for c in graph["concept_index"] for h in c["hits"]},
    }


# Fixed internal table/column names; all user data is parameterized.
_LAYOUT = {
    "graph_nodes": (("id",), ("work", "edition", "payload")),
    "graph_edges": (("id",), ("ordinal", "a", "b", "payload")),
    "graph_hits": (("phrase", "id"), ()),
}


def _read_rows(db, table, slot):
    keys, values = _LAYOUT[table]
    columns = ",".join(keys + values)
    return {tuple(row[:len(keys)]): tuple(row[len(keys):])
            for row in db.execute(f"SELECT {columns} FROM {table} WHERE slot=?", (slot,))}


def _sync(db, table, slot, old, new):
    keys, values = _LAYOUT[table]
    where = " AND ".join(k + "=?" for k in keys)
    removed = old.keys() - new.keys()
    inserted = new.keys() - old.keys()
    changed = {k for k in old.keys() & new.keys() if old[k] != new[k]}
    db.executemany(f"DELETE FROM {table} WHERE slot=? AND {where}",
                   [(slot, *k) for k in sorted(removed)])
    columns = ",".join(("slot",) + keys + values)
    marks = ",".join("?" for _ in range(1 + len(keys) + len(values)))
    db.executemany(f"INSERT INTO {table} ({columns}) VALUES ({marks})",
                   [(slot, *k, *new[k]) for k in sorted(inserted)])
    if changed:
        assignments = ",".join(v + "=?" for v in values)
        db.executemany(f"UPDATE {table} SET {assignments} WHERE slot=? AND {where}",
                       [(*new[k], slot, *k) for k in sorted(changed)])
    return {"inserted": len(inserted), "updated": len(changed), "deleted": len(removed),
            "unchanged": len(new) - len(inserted) - len(changed)}


class PersistentGraphStore(GraphStore):
    """Atomic snapshot and projection updates, with per-row diff accounting."""

    def __init__(self, path):
        super().__init__(path)
        with closing(self._connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS graph_nodes (
                    slot TEXT, id TEXT, work TEXT, edition TEXT, payload TEXT,
                    PRIMARY KEY(slot,id));
                CREATE TABLE IF NOT EXISTS graph_edges (
                    slot TEXT, id TEXT, ordinal INTEGER, a TEXT, b TEXT, payload TEXT,
                    PRIMARY KEY(slot,id));
                CREATE TABLE IF NOT EXISTS graph_hits (
                    slot TEXT, phrase TEXT, id TEXT, PRIMARY KEY(slot,phrase,id));
                CREATE INDEX IF NOT EXISTS graph_edge_a ON graph_edges(slot,a);
                CREATE INDEX IF NOT EXISTS graph_edge_b ON graph_edges(slot,b);
                CREATE INDEX IF NOT EXISTS graph_node_scope ON graph_nodes(slot,work,edition);
            """)

    def save(self, slot, entries, concepts, envelope, *, expected_digest=None,
             profile="standard", risk_policy="fidelity_v3"):
        return self.save_with_stats(slot, entries, concepts, envelope,
                                    expected_digest=expected_digest, profile=profile,
                                    risk_policy=risk_policy)["digest"]

    def save_with_stats(self, slot, entries, concepts, envelope, *, expected_digest=None,
                        profile="standard", risk_policy="fidelity_v3"):
        self._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        projection = _rows(graph)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT digest FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if (row[0] if row else None) != expected_digest:
                raise ValueError("Graph snapshot revision conflict")
            stats = {table: _sync(db, table, slot, _read_rows(db, table, slot), rows)
                     for table, rows in projection.items()}
            db.execute("INSERT INTO snapshots VALUES (?, ?, ?) "
                       "ON CONFLICT(slot) DO UPDATE SET digest=excluded.digest, payload=excluded.payload",
                       (slot, graph["audit_digest"], payload))
        return {"digest": graph["audit_digest"], "rows": stats}

    def session(self, slot, entries, concepts, envelope, **options):
        return PersistentGraphSession(self, slot, entries, concepts, envelope, **options)


class PersistentGraphSession(IndexedGraphSession):
    """Reuse existing query engine over validated slot-scoped SQL views."""

    def __init__(self, store, slot, entries, concepts, envelope, *,
                 profile="standard", risk_policy="fidelity_v3"):
        store._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        self.digest = graph["audit_digest"]
        self.concepts = frozenset(c["phrase"] for c in graph["concept_index"])
        self._db = store._connect()
        try:
            db = self._db
            # A parameterized TEMP scope table avoids interpolating slot names.
            db.execute("CREATE TEMP TABLE current_slot (slot TEXT PRIMARY KEY)")
            db.execute("INSERT INTO current_slot VALUES (?)", (slot,))
            db.commit()
            db.executescript("""
                CREATE TEMP VIEW nodes AS SELECT id,work,edition,payload
                    FROM graph_nodes WHERE slot=(SELECT slot FROM current_slot);
                CREATE TEMP VIEW edges AS SELECT ordinal,a,b,payload
                    FROM graph_edges WHERE slot=(SELECT slot FROM current_slot);
                CREATE TEMP VIEW hits AS SELECT phrase,id
                    FROM graph_hits WHERE slot=(SELECT slot FROM current_slot);
            """)
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            row = db.execute("SELECT digest,payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if row is None:
                raise KeyError(slot)
            if row != (self.digest, payload):
                raise ValueError("Graph snapshot stale or corrupt")
            for table, expected in _rows(graph).items():
                if _read_rows(db, table, slot) != expected:
                    raise ValueError("Graph index stale or corrupt")
        except Exception:
            self.close()
            raise
