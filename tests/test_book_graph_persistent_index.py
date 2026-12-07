import sqlite3
from contextlib import closing

import pytest

from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


def test_restart_and_query_parity(tmp_path):
    args = fixture()
    path = tmp_path / "graph.db"
    digest = PersistentGraphStore(path).save("suite", *args)
    store = PersistentGraphStore(path)
    with store.open_session("suite", *args) as session:
        assert session.digest == digest
        for phrase in args[1]:
            for depth in range(4):
                assert session.retrieve(phrase=phrase, depth=depth) == store.retrieve(
                    "suite", *args, phrase=phrase, depth=depth)


def test_incremental_review_change(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    with pytest.raises(ValueError, match="stale or corrupt"):
        store.load("suite", *args)
    new = store.save("suite", *args, expected_digest=digest)
    assert new != digest
    with store.open_session("suite", *args) as session:
        assert len(session.retrieve(phrase="nguồn nước")["nodes"]) == 2


def test_rollback_and_cas(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with pytest.raises(ValueError, match="conflict"):
        store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON snapshots "
                   "BEGIN SELECT RAISE(ABORT, 'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        store.save("suite", *args, expected_digest=digest)
    assert store.load("suite", *args)["audit_digest"] == digest


@pytest.mark.parametrize("table", ["graph_nodes", "graph_edges", "graph_hits"])
def test_corrupt_projection_rejected(tmp_path, table):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("DELETE FROM " + table + " WHERE slot=?", ("suite",))
    with pytest.raises(ValueError, match="stale or corrupt"):
        store.open_session("suite", *args)
