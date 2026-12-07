"""Private SQLite snapshot cache for reviewed book graphs.

Source and review revalidation is mandatory on every read. A trusted private
local directory is required; checksums are not authentication or encryption.
"""
import json
import os
from pathlib import Path
import sqlite3
import stat
from contextlib import closing

from src.books.book_knowledge_graph import build_book_graph

MAX_BYTES = 32 * 1024 * 1024


def _serialize(graph):
    data = json.dumps(graph, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(data.encode("utf-8")) > MAX_BYTES:
        raise ValueError("Graph snapshot exceeds storage budget")
    return data


class GraphStore:
    """One snapshot per explicit slot, compare-and-swap replacement."""

    def __init__(self, path):
        self.path = Path(path)
        if not self.path.exists() and not self.path.is_symlink():
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        self._check_path()
        with closing(self._connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS snapshots ("
                       "slot TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL)")

    def _check_path(self):
        mode = self.path.lstat().st_mode
        if not stat.S_ISREG(mode) or (os.name == "posix" and mode & 0o077):
            raise ValueError("Graph database must be a private regular file")

    def _connect(self):
        self._check_path()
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
    def _slot(slot):
        if not isinstance(slot, str) or not slot.strip() or len(slot) > 128:
            raise ValueError("Invalid graph slot")

    def save(self, slot, entries, concepts, envelope, *, expected_digest=None,
             profile="standard", risk_policy="fidelity_v3"):
        self._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT digest FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if (row[0] if row else None) != expected_digest:
                raise ValueError("Graph snapshot revision conflict")
            db.execute("INSERT INTO snapshots VALUES (?, ?, ?) "
                       "ON CONFLICT(slot) DO UPDATE SET digest=excluded.digest, payload=excluded.payload",
                       (slot, graph["audit_digest"], payload))
        return graph["audit_digest"]

    def load(self, slot, entries, concepts, envelope, *, profile="standard",
             risk_policy="fidelity_v3"):
        self._slot(slot)
        graph = build_book_graph(entries, concepts, envelope,
                                 profile=profile, risk_policy=risk_policy)
        payload = _serialize(graph)
        with closing(self._connect()) as db:
            row = db.execute("SELECT digest, payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
        if row is None:
            raise KeyError(slot)
        if row != (graph["audit_digest"], payload):
            raise ValueError("Graph snapshot stale or corrupt")
        return graph

    def retrieve(self, slot, entries, concepts, envelope, *, phrase,
                 work_id=None, edition=None, depth=1, limit=32,
                 profile="standard", risk_policy="fidelity_v3"):
        if type(depth) is not int or not 0 <= depth <= 3:
            raise ValueError("Invalid graph depth")
        if type(limit) is not int or not 1 <= limit <= 128:
            raise ValueError("Invalid graph result limit")
        if not isinstance(phrase, str) or phrase not in concepts:
            raise ValueError("Unknown exact concept phrase")
        graph = self.load(slot, entries, concepts, envelope,
                          profile=profile, risk_policy=risk_policy)
        nodes = {n["id"]: n for n in graph["nodes"]
                 if (work_id is None or n["work_id"] == work_id)
                 and (edition is None or n["edition"] == edition)}
        seeds = sorted({h["claim_id"] for c in graph["concept_index"]
                        if c["phrase"] == phrase for h in c["hits"]
                        if h["claim_id"] in nodes})
        adjacency = {k: set() for k in nodes}
        for edge in graph["edges"]:
            a, b = edge["source"], edge["target"]
            if a in nodes and b in nodes:
                adjacency[a].add(b)
                adjacency[b].add(a)
        seen = set(seeds)
        ordered = list(seeds)
        frontier = set(seeds)
        for _ in range(depth):
            frontier = {n for k in frontier for n in adjacency[k]} - seen
            seen.update(frontier)
            ordered.extend(sorted(frontier))
        selected = set(ordered[:limit])
        return {"audit_digest": graph["audit_digest"], "nodes": [nodes[k] for k in ordered[:limit]],
                "edges": [e for e in graph["edges"]
                          if e["source"] in selected and e["target"] in selected],
                "omitted_node_count": len(ordered) - len(selected),
                "scope": "literal_concept_and_reviewed_edge_navigation",
                "semantic_verified": False, "production_approved": False}
