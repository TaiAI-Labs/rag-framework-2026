"""Single-writer durable undo journal for Qdrant-backed AdvancedRAG.

The SQLite commit of each undo record precedes the corresponding Qdrant write.
An interrupted transaction is reversed in descending sequence order. Undo
operations restore original point IDs, payloads and vectors without inference.
Only the owning AdvancedRAG process may read/write the managed collections.
"""
import base64
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path

from src.core.qdrant_access import require_completed


class IndexRecoveryRequired(RuntimeError):
    """The index is not safe to serve until rollback succeeds."""


def _sync_directory(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class IndexJournal:
    POINT_BATCH_SIZE = 128

    def __init__(self, path, stores, *, recover_on_open=True):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        stores = tuple(stores)
        self.stores = {s.config.collection_name: s for s in stores}
        if not self.stores or any(s.config.provider != "qdrant" for s in stores):
            raise ValueError("Transactional indexing requires Qdrant")
        if len(self.stores) != len(stores):
            raise ValueError("Journal collections must be distinct")
        if any(s._journal is not None and not s._journal.closed for s in stores):
            raise IndexRecoveryRequired("Store already has a journal owner")
        identity = [
            (name, s.config.url or os.getenv("QDRANT_URL", ""),
             str(Path(s.config.persist_directory).resolve()) if s.config.persist_directory else "")
            for name, s in sorted(self.stores.items())
        ]
        self.identity = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        self.active = False
        self.blocked = False
        # Process-level ownership protects recovery and mutations from a second
        # journal owner. It cannot protect external Qdrant clients.
        self._lease = open(str(self.path) + ".lock", "a+b")
        try:
            self._claim_lease()
            fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
            os.close(fd)
            with self._db() as db:
                db.execute("CREATE TABLE IF NOT EXISTS tx (identity TEXT NOT NULL)")
                db.execute("CREATE TABLE IF NOT EXISTS undo (seq INTEGER PRIMARY KEY, data TEXT NOT NULL)")
                if not recover_on_open and db.execute(
                    "SELECT 1 FROM tx UNION ALL SELECT 1 FROM undo LIMIT 1"
                ).fetchone():
                    raise IndexRecoveryRequired("Pending journal requires a recovery owner")
            _sync_directory(self.path.parent)
            if recover_on_open:
                self.recover()
        except BaseException:
            self.close()
            raise
        for store in stores:
            store._journal = self

    def _claim_lease(self):
        try:
            if os.name == "nt":
                import msvcrt
                self._lease.seek(0)
                if not self._lease.read(1):
                    self._lease.write(b"0")
                    self._lease.flush()
                self._lease.seek(0)
                msvcrt.locking(self._lease.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._lease.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise IndexRecoveryRequired("Could not acquire index journal lease") from exc

    @contextmanager
    def _db(self):
        # A different owner may have acquired the lease since close(). In
        # particular, never replay or clear its pending transaction.
        if self.closed:
            raise IndexRecoveryRequired("Index journal lease has been released")
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        finally:
            db.close()

    @property
    def closed(self):
        return self._lease.closed

    def close(self):
        if self.active:
            raise RuntimeError("Cannot close an active index transaction")
        self._lease.close()

    def begin(self):
        if self.blocked or self.active:
            raise IndexRecoveryRequired("Index transaction unavailable")
        with self._db() as db:
            if db.execute("SELECT COUNT(*) FROM tx").fetchone()[0]:
                self.blocked = True
                raise IndexRecoveryRequired("Unresolved index journal")
            db.execute("INSERT INTO tx VALUES (?)", (self.identity,))
        self.active = True

    def _append(self, record):
        if not self.active:
            raise IndexRecoveryRequired("Mutation outside index transaction")
        with self._db() as db:
            db.execute("INSERT INTO undo(data) VALUES (?)",
                       (json.dumps(record, ensure_ascii=False, allow_nan=False),))

    def before_points(self, store, ids=None, selector=None):
        if not self.active:
            raise IndexRecoveryRequired("Mutation outside index transaction")
        with store.borrow_qdrant_client() as client:
            self._capture_points(client, store.config.collection_name, ids, selector)

    def _capture_points(self, client, name, ids, selector):
        if ids is not None:
            ids = list(dict.fromkeys(ids))
            for start in range(0, len(ids), self.POINT_BATCH_SIZE):
                batch = ids[start:start + self.POINT_BATCH_SIZE]
                old = client.retrieve(name, ids=batch, with_payload=True, with_vectors=True)
                self._record_points(name, batch, old)
        else:
            offset = None
            while True:
                old, offset = client.scroll(name, scroll_filter=selector, offset=offset,
                                            limit=self.POINT_BATCH_SIZE, with_payload=True, with_vectors=True)
                if old:
                    self._record_points(name, [point.id for point in old], old)
                if offset is None:
                    break

    def _record_points(self, name, ids, old):
        points = [{"id": p.id, "vector": p.vector, "payload": p.payload or {}} for p in old]
        if any(p["vector"] is None for p in points):
            raise RuntimeError("Journal requires complete point vectors")
        self._append({"kind": "points", "store": name, "ids": ids, "old": points})

    def before_manifest(self, path):
        path = Path(path).resolve()
        old = base64.b64encode(path.read_bytes()).decode("ascii") if path.exists() else None
        self._append({"kind": "file", "path": str(path), "old": old})

    def _undo(self, record):
        if record["kind"] == "points":
            from qdrant_client import models

            store = self.stores[record["store"]]
            name = store.config.collection_name
            with store.borrow_qdrant_client(create_collection=False) as client:
                old = record["old"]
                if old:
                    result = client.upsert(name, points=[models.PointStruct(**point) for point in old], wait=True)
                    require_completed(result)
                original = {point["id"] for point in old}
                inserted = [point_id for point_id in record["ids"] if point_id not in original]
                if inserted:
                    result = client.delete(name, models.PointIdsList(points=inserted), wait=True)
                    require_completed(result)
        elif record["kind"] == "file":
            path = Path(record["path"])
            if record["old"] is None:
                if path.exists():
                    path.unlink()
                    _sync_directory(path.parent)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".rollback-")
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(base64.b64decode(record["old"]))
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(tmp, path)
                    _sync_directory(path.parent)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
        else:
            raise ValueError("Unknown undo record")

    def _clear(self):
        with self._db() as db:
            db.execute("DELETE FROM undo")
            db.execute("DELETE FROM tx")

    def commit(self):
        if not self.active:
            raise RuntimeError("No active transaction")
        self._clear()
        self.active = False

    def _check_replay_collections(self, db, leases):
        """Check every affected collection before changing any points or files."""
        checked = set()
        for (data,) in db.execute("SELECT data FROM undo"):
            record = json.loads(data)
            if record["kind"] == "file":
                continue
            if record["kind"] != "points" or record.get("store") not in self.stores:
                raise IndexRecoveryRequired("Unknown index journal target")
            name = record["store"]
            if name in checked:
                continue
            # The journal only contains changed IDs. Recreating a missing
            # collection from these records would silently lose all other IDs.
            store = self.stores[name]
            client = leases.enter_context(store.borrow_qdrant_client(create_collection=False))
            if client.collection_exists(name) is not True:
                raise IndexRecoveryRequired(f"Cannot replay journal for missing collection {name!r}")
            checked.add(name)

    def recover(self):
        self.blocked = True
        self.active = False
        with ExitStack() as leases, self._db() as db:
            tx = db.execute("SELECT identity FROM tx").fetchall()
            if not tx:
                if db.execute("SELECT COUNT(*) FROM undo").fetchone()[0]:
                    raise IndexRecoveryRequired("Orphaned undo records")
                self.blocked = False
                return False
            if tx != [(self.identity,)]:
                raise IndexRecoveryRequired("Journal collection topology does not match")
            self._check_replay_collections(db, leases)
            # Read in reverse order, one batch at a time. Keep ALL undo records
            # until successful completion so retry after another crash is safe.
            for (data,) in db.execute("SELECT data FROM undo ORDER BY seq DESC"):
                self._undo(json.loads(data))
        self._clear()
        self.blocked = False
        return True
