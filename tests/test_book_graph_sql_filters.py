"""Bound graph SQL filters remain literal data."""
import pytest

from src.books.book_graph_disk_query import DiskGraphSession
from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


@pytest.mark.parametrize("field", ["work_id", "edition"])
@pytest.mark.parametrize("value", ["' OR 1=1 --", '"; DROP TABLE graph_nodes; --'])
def test_literal_sql_filter(tmp_path, field, value):
    args = fixture()
    store = PersistentGraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with store.open_session("suite", *args) as ram, DiskGraphSession(store, "suite", *args) as disk:
        for depth in range(4):
            q = {"phrase": "nguồn nước", "depth": depth, field: value}
            expected = store.retrieve("suite", *args, **q)
            assert ram.retrieve(**q) == disk.retrieve(**q) == expected
            assert not expected["nodes"] and not expected["edges"]
        q = {"phrase": "nguồn nước", "depth": 1}
        assert ram.retrieve(**q) == disk.retrieve(**q) == store.retrieve("suite", *args, **q)
        assert len(ram.retrieve(**q)["nodes"]) == 4
    assert store.load("suite", *args)["audit_digest"] == digest
