"""Read-only, bounded structural navigation; no semantic verification."""
from contextlib import closing
import json

from src.books.graph_projection_storage import GraphProjectionStorage, _key, _prepare


class ProjectionQuerySession:
    """Validate expected projection inside the read transaction; close promptly."""

    def __init__(self, store, slot, expected_projection):
        if not isinstance(store, GraphProjectionStorage):
            raise TypeError("GraphProjectionStorage required")
        _key(slot)
        digest, payload, rows = _prepare(expected_projection)
        self.digest, self._slot = digest, slot
        self._db = store._connect()
        try:
            self._db.execute("PRAGMA query_only=ON")
            self._db.execute("BEGIN")
            found = self._db.execute(
                "SELECT digest,payload FROM snapshots WHERE slot=?", (slot,)).fetchone()
            if found is None:
                raise KeyError(slot)
            if found != (digest, payload) or store._read_rows(self._db, slot) != rows:
                raise ValueError("Projection stale or corrupt")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None

    def __enter__(self):
        if self._db is None:
            raise RuntimeError("Projection session closed")
        return self

    def __exit__(self, *_):
        self.close()

    def retrieve(self, *, phrase, work=None, edition=None, depth=1, limit=32):
        if self._db is None:
            raise RuntimeError("Projection session closed")
        _key(phrase)
        for value in (work, edition):
            if value is not None:
                _key(value)
        if type(depth) is not int or not 0 <= depth <= 3:
            raise ValueError("Invalid projection depth")
        if type(limit) is not int or not 1 <= limit <= 128:
            raise ValueError("Invalid projection limit")
        db, slot = self._db, self._slot
        params = (work, work, edition, edition)
        seeds = [r[0] for r in db.execute(
            "SELECT n.id FROM hits h JOIN nodes n ON n.slot=h.slot AND n.id=h.id "
            "WHERE h.slot=? AND h.phrase=? AND (? IS NULL OR n.work=?) "
            "AND (? IS NULL OR n.edition=?) ORDER BY n.id",
            (slot, phrase, *params))]
        seen, ordered, frontier = set(seeds), list(seeds), seeds
        for _ in range(depth):
            if not frontier:
                break
            following = set()
            for node in frontier:
                with closing(db.execute(
                    "SELECT n.id FROM edges e JOIN nodes n ON n.slot=e.slot AND n.id=e.b "
                    "WHERE e.slot=? AND e.a=? AND (? IS NULL OR n.work=?) "
                    "AND (? IS NULL OR n.edition=?) "
                    "UNION SELECT n.id FROM edges e JOIN nodes n ON n.slot=e.slot AND n.id=e.a "
                    "WHERE e.slot=? AND e.b=? AND (? IS NULL OR n.work=?) "
                    "AND (? IS NULL OR n.edition=?)",
                    (slot, node, *params, slot, node, *params))) as cursor:
                    following.update(row[0] for row in cursor)
            frontier = sorted(following - seen)
            seen.update(frontier)
            ordered.extend(frontier)
        selected = ordered[:limit]
        nodes = [json.loads(db.execute(
            "SELECT payload FROM nodes WHERE slot=? AND id=?", (slot, key)).fetchone()[0])
                 for key in selected]
        selected_set = set(selected)
        matched = []
        for key in selected:
            with closing(db.execute(
                "SELECT ordinal,b,payload FROM edges WHERE slot=? AND a=?",
                (slot, key))) as cursor:
                matched.extend((ordinal, payload) for ordinal, target, payload in cursor
                               if target in selected_set)
        edges = [json.loads(payload) for _, payload in sorted(matched)]
        return {"digest": self.digest, "nodes": nodes, "edges": edges,
                "omitted_node_count": len(ordered) - len(selected),
                "scope": "literal_structural_navigation_only",
                "semantic_verified": False, "production_approved": False}
