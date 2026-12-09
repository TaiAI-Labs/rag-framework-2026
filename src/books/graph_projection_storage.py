"""Private structural graph projection storage, not reviewed graph construction.

Callers must supply the independently reconstructed expected projection for
every read. This module does not validate source rights, claims, evidence,
or semantic relations. No graph builder, inference or runtime dispatch.
Use an operator-controlled private local directory. Digests are not signatures.
"""
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat

MAX_BYTES = 32 * 1024 * 1024
MAX_NODES = 4096
MAX_EDGES = 8192
MAX_HITS = 65536


def _key(value):
    if (not isinstance(value, str) or not value.strip()
            or len(value) > 512 or "\x00" in value):
        raise ValueError("Invalid projection identifier")
    return value


def _canonical(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)
    if len(data.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Projection exceeds storage budget")
    return data


def _prepare(projection):
    """Validate only a narrow structural schema; never certify graph semantics."""
    if not isinstance(projection, dict) or set(projection) != {"nodes", "edges", "hits"}:
        raise ValueError("Invalid structural projection")
    nodes, edges, hits = (projection[k] for k in ("nodes", "edges", "hits"))
    for rows, cap in ((nodes, MAX_NODES), (edges, MAX_EDGES), (hits, MAX_HITS)):
        if not isinstance(rows, list) or len(rows) > cap:
            raise ValueError("Projection row budget exceeded")
    node_rows, edge_rows, hit_rows = {}, {}, set()
    for row in nodes:
        if not isinstance(row, dict) or set(row) != {"id", "work", "edition", "text"}:
            raise ValueError("Invalid projection node")
        key, work, edition = (_key(row[k]) for k in ("id", "work", "edition"))
        if key in node_rows or not isinstance(row["text"], str):
            raise ValueError("Duplicate or invalid projection node")
        node_rows[key] = (work, edition, _canonical(row))
    edge_ids = set()
    for ordinal, row in enumerate(edges):
        if not isinstance(row, dict) or set(row) != {"id", "source", "target", "relation"}:
            raise ValueError("Invalid projection edge")
        key, a, b, _ = (_key(row[k]) for k in ("id", "source", "target", "relation"))
        if key in edge_ids or a not in node_rows or b not in node_rows:
            raise ValueError("Duplicate edge or missing endpoint")
        edge_ids.add(key)
        edge_rows[ordinal] = (a, b, _canonical(row))
    for row in hits:
        if not isinstance(row, dict) or set(row) != {"phrase", "id"}:
            raise ValueError("Invalid projection hit")
        phrase, key = (_key(row[k]) for k in ("phrase", "id"))
        if key not in node_rows or (phrase, key) in hit_rows:
            raise ValueError("Duplicate hit or missing endpoint")
        hit_rows.add((phrase, key))
    payload = _canonical(projection)
    digest = sha256(payload.encode("utf-8")).hexdigest()
    return digest, payload, (node_rows, edge_rows, hit_rows)


class GraphProjectionStorage:
    """Atomic snapshot and normalized row projection; structural checks only."""

    def __init__(self, path):
        self.path = Path(path)
        if not self.path.exists() and not self.path.is_symlink():
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        with closing(self._connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots (
                    slot TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS nodes (
                    slot TEXT, id TEXT, work TEXT, edition TEXT, payload TEXT,
                    PRIMARY KEY(slot,id));
                CREATE TABLE IF NOT EXISTS edges (
                    slot TEXT, ordinal INTEGER, a TEXT, b TEXT, payload TEXT,
                    PRIMARY KEY(slot,ordinal));
                CREATE TABLE IF NOT EXISTS hits (
                    slot TEXT, phrase TEXT, id TEXT, PRIMARY KEY(slot,phrase,id));
                CREATE INDEX IF NOT EXISTS edge_a ON edges(slot,a);
                CREATE INDEX IF NOT EXISTS edge_b ON edges(slot,b);
                CREATE INDEX IF NOT EXISTS node_scope ON nodes(slot,work,edition);
            """)

    def _connect(self):
        mode = self.path.lstat().st_mode
        if not stat.S_ISREG(mode) or (os.name == "posix" and mode & 0o077):
            raise ValueError("Projection database must be a private regular file")
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA synchronous=FULL")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BYTES + 4096)
        except Exception:
            db.close()
            raise
        return db

    @staticmethod
    def _read_rows(db, slot):
        return (
            {r[0]: tuple(r[1:]) for r in db.execute(
                "SELECT id,work,edition,payload FROM nodes WHERE slot=?", (slot,))},
            {r[0]: tuple(r[1:]) for r in db.execute(
                "SELECT ordinal,a,b,payload FROM edges WHERE slot=?", (slot,))},
            set(db.execute("SELECT phrase,id FROM hits WHERE slot=?", (slot,))),
        )

    @staticmethod
    def _write_rows(db, slot, old, new):
        old_nodes, old_edges, old_hits = old
        nodes, edges, hits = new
        db.executemany("DELETE FROM nodes WHERE slot=? AND id=?",
                       [(slot, k) for k in old_nodes.keys() - nodes.keys()])
        db.executemany("INSERT OR REPLACE INTO nodes VALUES (?,?,?,?,?)",
                       [(slot, k, *v) for k, v in nodes.items() if old_nodes.get(k) != v])
        db.executemany("DELETE FROM edges WHERE slot=? AND ordinal=?",
                       [(slot, k) for k in old_edges.keys() - edges.keys()])
        db.executemany("INSERT OR REPLACE INTO edges VALUES (?,?,?,?,?)",
                       [(slot, k, *v) for k, v in edges.items() if old_edges.get(k) != v])
        db.executemany("DELETE FROM hits WHERE slot=? AND phrase=? AND id=?",
                       [(slot, *k) for k in old_hits - hits])
        db.executemany("INSERT INTO hits VALUES (?,?,?)",
                       [(slot, *k) for k in hits - old_hits])

    def save(self, slot, projection, *, expected_digest=None):
        _key(slot)
        digest, payload, rows = _prepare(projection)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT digest,payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if (old[0] if old else None) != expected_digest:
                raise ValueError("Projection revision conflict")
            previous = self._read_rows(db, slot)
            # Never silently repair corrupt prior state as part of replacement.
            if old is None:
                if any(previous):
                    raise ValueError("Orphan projection rows")
            else:
                old_digest, old_payload, old_rows = _prepare(json.loads(old[1]))
                if (old_digest, old_payload) != old or previous != old_rows:
                    raise ValueError("Previous projection stale or corrupt")
            self._write_rows(db, slot, previous, rows)
            db.execute("INSERT INTO snapshots VALUES (?,?,?) ON CONFLICT(slot) DO UPDATE "
                       "SET digest=excluded.digest,payload=excluded.payload",
                       (slot, digest, payload))
            if self._read_rows(db, slot) != rows:
                raise ValueError("Projection write mismatch")
        return digest

    def load(self, slot, expected_projection):
        """Require an exact independently provided expected projection."""
        _key(slot)
        digest, payload, rows = _prepare(expected_projection)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN")
            row = db.execute("SELECT digest,payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if row is None:
                raise KeyError(slot)
            if row != (digest, payload) or self._read_rows(db, slot) != rows:
                raise ValueError("Projection stale or corrupt")
        return {"digest": digest, "projection": json.loads(payload),
                "scope": "structural_projection_only", "semantic_verified": False,
                "production_approved": False}
