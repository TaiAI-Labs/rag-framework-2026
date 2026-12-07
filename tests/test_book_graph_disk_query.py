import copy
import itertools
import sqlite3
from contextlib import closing

import pytest

from src.books.book_graph_disk_query import DiskGraphSession
from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


def test_disk_parity_restart_and_slot_isolation(tmp_path):
    args = fixture()
    path = tmp_path / "graph.db"
    store = PersistentGraphStore(path)
    store.save("suite", *args)
    store.save("other", *args)
    store = PersistentGraphStore(path)
    with DiskGraphSession(store, "suite", *args) as disk, store.open_session("suite", *args) as ram:
        for phrase, work, edition, depth, limit in itertools.product(
            args[1], [None, "fixture-1", "missing"], [None, "v1", "v2"], range(4), [1, 128]
        ):
            options = dict(phrase=phrase, work_id=work, edition=edition, depth=depth, limit=limit)
            assert disk.retrieve(**options) == ram.retrieve(**options)


def test_changed_rows_rollback(tmp_path):
    args = fixture()
    changed = copy.deepcopy(args)
    changed[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("CREATE TRIGGER fail_update BEFORE UPDATE ON snapshots "
                   "BEGIN SELECT RAISE(ABORT, 'injected'); END")
    with pytest.raises(sqlite3.IntegrityError):
        store.save("suite", *changed, expected_digest=digest)
    with DiskGraphSession(store, "suite", *args) as disk:
        assert disk.digest == digest
        assert len(disk.retrieve(phrase="nguồn nước")["nodes"]) == 4


def test_stale_review_rejected(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    with pytest.raises(ValueError, match="stale or corrupt"):
        DiskGraphSession(store, "suite", *args)


def test_disk_projection_corruption_rejected(tmp_path):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("DELETE FROM graph_hits WHERE slot=?", ("suite",))
    with pytest.raises(ValueError, match="stale or corrupt"):
        DiskGraphSession(store, "suite", *args)


@pytest.mark.parametrize("filters", [
    {"work_id": "' OR 1=1 --"},
    {"edition": "v1' OR '1'='1"},
    {"work_id": "fixture-1", "edition": "v1'; DROP TABLE graph_nodes; --"},
    {"work_id": "", "edition": ""},
])
def test_literal_filters_do_not_change_query_scope(tmp_path, filters):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    store.save("other", *args)
    options = dict(phrase="nguồn nước", depth=3, limit=128, **filters)
    expected = store.retrieve("suite", *args, **options)
    with DiskGraphSession(store, "suite", *args) as disk, store.open_session("suite", *args) as ram:
        assert disk.retrieve(**options) == expected
        assert ram.retrieve(**options) == expected
        assert expected["nodes"] == []
        assert expected["edges"] == []
        assert disk.retrieve(phrase="nguồn nước") == ram.retrieve(phrase="nguồn nước")
        with pytest.raises(ValueError, match="Unknown exact"):
            disk.retrieve(phrase="' OR 1=1 --")
        with pytest.raises(ValueError, match="Unknown exact"):
            ram.retrieve(phrase="' OR 1=1 --")
    assert store.load("other", *args)["audit_digest"] == store.load("suite", *args)["audit_digest"]
