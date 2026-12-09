import os
import sqlite3
from contextlib import closing

import pytest

from src.books.book_graph_store import GraphStore
from src.books.book_knowledge_graph import build_book_graph
from tests.test_book_knowledge_graph import fixture


def test_restart_parity(tmp_path):
    args = fixture()
    path = tmp_path / "graph.db"
    digest = GraphStore(path).save("suite", *args)
    expected = build_book_graph(*args)
    assert digest == expected["audit_digest"]
    assert GraphStore(path).load("suite", *args) == expected


def test_conflict_and_replace(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with pytest.raises(ValueError, match="conflict"):
        store.save("suite", *args)
    assert store.save("suite", *args, expected_digest=digest) == digest
    assert store.load("suite", *args)["audit_digest"] == digest


def test_transaction_rollback(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON snapshots "
                   "BEGIN SELECT RAISE(ABORT, 'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        store.save("suite", *args, expected_digest=digest)
    assert store.load("suite", *args)["audit_digest"] == digest


def test_corrupt_payload(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("UPDATE snapshots SET payload='{}'")
    with pytest.raises(ValueError, match="stale or corrupt"):
        store.load("suite", *args)


def test_changed_reviews_rejected(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    with pytest.raises(ValueError, match="stale or corrupt"):
        store.load("suite", *args)


def test_literal_retrieval_and_hops(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    shallow = store.retrieve("suite", *args, phrase="nguồn nước", depth=0)
    deep = store.retrieve("suite", *args, phrase="nguồn nước", depth=1)
    assert len(shallow["nodes"]) == 2
    assert len(deep["nodes"]) == 4 and len(deep["edges"]) == 2
    assert not deep["semantic_verified"]
    assert all(n["evidence"] for n in deep["nodes"])


def test_edition_and_work_isolation(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    result = store.retrieve("suite", *args, phrase="nguồn nước",
                            work_id="fixture-1", edition="v1")
    assert len(result["nodes"]) == 2
    assert all(n["work_id"] == "fixture-1" for n in result["nodes"])
    assert not store.retrieve("suite", *args, phrase="nguồn nước", edition="v2")["nodes"]


def test_limits_and_missing_slot(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    with pytest.raises(KeyError):
        store.load("missing", *args)
    store.save("suite", *args)
    result = store.retrieve("suite", *args, phrase="nguồn nước", limit=1)
    assert len(result["nodes"]) == 1 and result["omitted_node_count"] == 3
    with pytest.raises(ValueError):
        store.retrieve("suite", *args, phrase="nguồn nước", depth=4)
    with pytest.raises(ValueError):
        store.retrieve("suite", *args, phrase="missing")


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_private_path(tmp_path):
    path = tmp_path / "graph.db"
    GraphStore(path)
    assert path.stat().st_mode & 0o077 == 0
    link = tmp_path / "link.db"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        GraphStore(link)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        GraphStore(path)
