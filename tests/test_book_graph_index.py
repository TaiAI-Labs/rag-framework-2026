import itertools

import pytest

from src.books.book_graph_index import IndexedGraphSession
from src.books.book_graph_store import GraphStore
from tests.test_book_knowledge_graph import fixture


def test_query_parity(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with IndexedGraphSession(store, "suite", *args) as index:
        for phrase, work, edition, depth, limit in itertools.product(
            args[1], [None, "fixture-1", "missing"], [None, "v1", "v2"], range(4), [1, 128]
        ):
            options = dict(phrase=phrase, work_id=work, edition=edition, depth=depth, limit=limit)
            assert index.retrieve(**options) == store.retrieve("suite", *args, **options)


def test_reopen_and_review_change(tmp_path):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    digest = store.save("suite", *args)
    with IndexedGraphSession(store, "suite", *args) as old:
        args[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
            "C1.K1": "uncertain", "C1.K2": "uncertain"}
        with pytest.raises(ValueError, match="stale or corrupt"):
            IndexedGraphSession(store, "suite", *args)
        store.save("suite", *args, expected_digest=digest)
        with IndexedGraphSession(store, "suite", *args) as new:
            assert new.digest != old.digest
            assert len(new.retrieve(phrase="nguồn nước")["nodes"]) == 2
            assert len(old.retrieve(phrase="nguồn nước")["nodes"]) == 4


@pytest.mark.parametrize("options", [{"depth": 4}, {"limit": 0}, {"phrase": "unknown"},
                                      {"work_id": 1}, {"edition": []}])
def test_invalid_query(tmp_path, options):
    args = fixture()
    store = GraphStore(tmp_path / "graph.db")
    store.save("suite", *args)
    with IndexedGraphSession(store, "suite", *args) as index:
        query = {"phrase": "nguồn nước", **options}
        with pytest.raises(ValueError):
            index.retrieve(**query)
