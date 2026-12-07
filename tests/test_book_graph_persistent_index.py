import sqlite3
from contextlib import closing

import pytest

from src.books.book_graph_persistent_index import PersistentGraphStore
from src.books.book_graph_store import GraphStore
from tests.test_book_knowledge_graph import fixture


def test_restart_and_parity(tmp_path):
    args = fixture()
    path = tmp_path / "graph.db"
    store = PersistentGraphStore(path)
    store.save("suite", *args)
    store = PersistentGraphStore(path)
    with store.session("suite", *args) as session:
        for phrase in args[1]:
            for depth in range(4):
                for limit in (1, 128):
                    q = dict(phrase=phrase, depth=depth, limit=limit)
                    assert session.retrieve(**q) == store.retrieve("suite", *args, **q)


def test_incremental_and_noop(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    first = store.save_with_stats("suite", *args)
    same = store.save_with_stats("suite", *args, expected_digest=first["digest"])
    assert all(r["inserted"] == r["updated"] == r["deleted"] == 0
               for r in same["rows"].values())
    args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    changed = store.save_with_stats("suite", *args, expected_digest=same["digest"])
    assert changed["rows"]["graph_nodes"]["deleted"] == 2
    assert changed["rows"]["graph_nodes"]["unchanged"] == 2
    assert changed["rows"]["graph_edges"]["deleted"] == 1
    with store.session("suite", *args) as session:
        assert len(session.retrieve(phrase="nguồn nước")["nodes"]) == 2


def test_atomic_rollback(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TRIGGER fail_snapshot BEFORE UPDATE ON snapshots "
                   "BEGIN SELECT RAISE(ABORT, 'injected'); END")
    changed = fixture()
    changed[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    with pytest.raises(sqlite3.IntegrityError):
        store.save("suite", *changed, expected_digest=digest)
    with store.session("suite", *args) as session:
        assert len(session.retrieve(phrase="nguồn nước")["nodes"]) == 4


@pytest.mark.parametrize("table", ["graph_nodes", "graph_edges", "graph_hits"])
def test_corrupt_projection(tmp_path, table):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute(f"DELETE FROM {table}")
    with pytest.raises(ValueError, match="index stale or corrupt"):
        store.session("suite", *args)


def test_slot_isolation_and_conflict(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    store.save("other", *args)
    with pytest.raises(ValueError, match="conflict"):
        store.save("suite", *args)
    changed = fixture()
    changed[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    store.save("suite", *changed, expected_digest=digest)
    with store.session("other", *args) as session:
        assert len(session.retrieve(phrase="nguồn nước")["nodes"]) == 4
    with pytest.raises(ValueError, match="snapshot stale or corrupt"):
        store.session("suite", *args)


def test_legacy_snapshot_requires_explicit_index_build(tmp_path):
    args = fixture()
    path = tmp_path / "graph.db"
    digest = GraphStore(path).save("suite", *args)
    store = PersistentGraphStore(path)
    with pytest.raises(ValueError, match="index stale or corrupt"):
        store.session("suite", *args)
    assert store.save("suite", *args, expected_digest=digest) == digest
    with store.session("suite", *args) as session:
        assert session.digest == digest
