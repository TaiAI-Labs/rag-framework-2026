import sqlite3
from contextlib import closing

import pytest

from scripts.graph_projection_reference import cases, fixture, reference
from src.books.graph_projection_query import ProjectionQuerySession
from src.books.graph_projection_storage import GraphProjectionStorage


@pytest.mark.parametrize("n", [100, 1000, 4096])
def test_exact_parity_all_depths_limits_and_filters(tmp_path, n):
    graph = fixture(n)
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    store.save("a", graph)
    with ProjectionQuerySession(store, "a", graph) as session:
        for opts in cases():
            assert session.retrieve(**opts) == reference(graph, **opts)


def test_explicit_cycle_order_and_omissions(tmp_path):
    graph = {"nodes": [{"id": k, "work": "w", "edition": "v", "text": k}
                       for k in ("z", "a", "b", "c")],
             "edges": [{"id": str(i), "source": a, "target": b, "relation": "link"}
                       for i, (a, b) in enumerate((("z", "a"), ("a", "c"), ("c", "b"),
                                                   ("b", "z"), ("a", "a")))],
             "hits": [{"phrase": "p", "id": "z"}]}
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    store.save("a", graph)
    with ProjectionQuerySession(store, "a", graph) as session:
        result = session.retrieve(phrase="p", depth=3, limit=3)
        assert [node["id"] for node in result["nodes"]] == ["z", "a", "b"]
        assert [edge["id"] for edge in result["edges"]] == ["0", "3", "4"]
        assert result["omitted_node_count"] == 1


@pytest.mark.parametrize("opts", [{"depth": -1}, {"depth": 4}, {"depth": True},
                                  {"limit": 0}, {"limit": 129}, {"limit": False},
                                  {"phrase": ""}, {"phrase": 42}, {"work": []},
                                  {"edition": ""}])
def test_invalid_options(tmp_path, opts):
    graph = fixture(10)
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    store.save("a", graph)
    with ProjectionQuerySession(store, "a", graph) as session:
        with pytest.raises(ValueError):
            session.retrieve(**{"phrase": "rare", **opts})


@pytest.mark.parametrize("sql", [
    "UPDATE nodes SET payload='{}' WHERE slot='a'",
    "DELETE FROM edges WHERE slot='a'",
    "DELETE FROM hits WHERE slot='a'",
    "UPDATE snapshots SET payload='{}' WHERE slot='a'",
])
def test_reject_tampered_rows_before_query(tmp_path, sql):
    path = tmp_path / "graph.sqlite"
    graph = fixture(10)
    store = GraphProjectionStorage(path)
    store.save("a", graph)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(sql)
    with pytest.raises(ValueError, match="stale or corrupt"):
        ProjectionQuerySession(store, "a", graph)


def test_slot_isolation_and_revision_revalidation(tmp_path):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    graph, other = fixture(10), fixture(20)
    revision = store.save("a", graph)
    store.save("b", other)
    with ProjectionQuerySession(store, "a", graph) as session:
        assert session.retrieve(phrase="common") == reference(graph, phrase="common")
    store.save("a", other, expected_digest=revision)
    with pytest.raises(ValueError):
        ProjectionQuerySession(store, "a", graph)
    with ProjectionQuerySession(store, "b", other) as session:
        assert session.retrieve(phrase="common") == reference(other, phrase="common")
    with pytest.raises(KeyError):
        ProjectionQuerySession(store, "missing", graph)


def test_read_transaction_blocks_writer_and_closes(tmp_path):
    path = tmp_path / "graph.sqlite"
    graph = fixture(10)
    store = GraphProjectionStorage(path)
    store.save("a", graph)
    with ProjectionQuerySession(store, "a", graph) as session:
        with closing(sqlite3.connect(path, timeout=0.05)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("DELETE FROM nodes WHERE slot='a'")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                writer.commit()
            writer.rollback()
        assert session.retrieve(phrase="rare") == reference(graph, phrase="rare")
    session.close()
    with pytest.raises(RuntimeError, match="closed"):
        session.retrieve(phrase="rare")
    with closing(sqlite3.connect(path, timeout=0.05)) as writer, writer:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE snapshots SET digest=digest WHERE slot='a'")
