"""Abrupt process-exit acceptance for the integrated persistent projection."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


_CHILD = """
import os
import sys
from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture

path, digest, phase = sys.argv[1:]
args = fixture()
args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
    "C1.K1": "uncertain", "C1.K2": "uncertain"}

class CrashStore(PersistentGraphStore):
    armed = False
    def _connect(self):
        db = super()._connect()
        if self.armed and phase == "before_commit":
            def crash():
                os._exit(73)
            db.create_function("crash_before_commit", 0, crash)
            db.execute("CREATE TEMP TRIGGER crash_snapshot BEFORE UPDATE ON snapshots "
                       "BEGIN SELECT crash_before_commit(); END")
        return db

store = CrashStore(path)
store.armed = True
store.save("suite", *args, expected_digest=digest)
os._exit(74)
"""


def _changed():
    args = fixture()
    args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    return args


@pytest.mark.parametrize("phase,code", [("before_commit", 73), ("after_commit", 74)])
def test_abrupt_exit_snapshot_projection_parity(tmp_path, phase, code):
    path = tmp_path / "graph.db"
    args = fixture()
    store = PersistentGraphStore(path)
    digest = store.save("suite", *args)
    other = store.save("other", *args)
    before = store.load("suite", *args)
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(path), digest, phase],
        cwd=Path(__file__).resolve().parents[1], timeout=30, check=False,
        capture_output=True, env=os.environ.copy())
    assert result.returncode == code, result.stderr.decode(errors="replace")
    reopened = PersistentGraphStore(path)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert reopened.load("other", *args)["audit_digest"] == other
    if phase == "before_commit":
        assert reopened.load("suite", *args) == before
        with pytest.raises(ValueError, match="stale or corrupt"):
            reopened.load("suite", *_changed())
        reopened.save("suite", *_changed(), expected_digest=digest)
    else:
        with pytest.raises(ValueError, match="stale or corrupt"):
            reopened.load("suite", *args)
        with pytest.raises(ValueError, match="conflict"):
            reopened.save("suite", *args, expected_digest=digest)
    changed = _changed()
    with reopened.open_session("suite", *changed) as session:
        for phrase in changed[1]:
            for depth in range(4):
                q = dict(phrase=phrase, depth=depth)
                assert session.retrieve(**q) == reopened.retrieve("suite", *changed, **q)
        assert len(session.retrieve(phrase="nguồn nước")["nodes"]) == 2


def test_changed_rows_rollback(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    before = store.load("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TRIGGER fail_changed BEFORE UPDATE ON snapshots "
                   "BEGIN SELECT RAISE(ABORT, 'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        store.save("suite", *_changed(), expected_digest=digest)
    assert store.load("suite", *args) == before


def test_noop_projection_has_no_row_writes(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        for table in ("graph_nodes", "graph_edges", "graph_hits"):
            for operation in ("INSERT", "UPDATE", "DELETE"):
                # All identifiers are fixed test constants.
                db.execute(f"CREATE TRIGGER guard_{table}_{operation} BEFORE {operation} ON {table} "
                           "BEGIN SELECT RAISE(ABORT, 'unexpected row write'); END")
    assert store.save("suite", *args, expected_digest=digest) == digest
