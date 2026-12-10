"""Authored structural fixtures; independent in-memory traversal oracle."""
import copy
import sqlite3
from contextlib import closing

import pytest

from src.books.graph_projection_query import query_projection
from src.books.graph_projection_storage import GraphProjectionStorage
from tests.test_graph_projection_storage import fixture


def reference(projection, phrase, depth, limit, work=None, edition=None):
    nodes = {n["id"]: n for n in projection["nodes"]
             if (work is None or n["work"] == work)
             and (edition is None or n["edition"] == edition)}
    seeds = sorted({h["id"] for h in projection["hits"]
                    if h["phrase"] == phrase and h["id"] in nodes})
    visited = set(seeds)
    order = list(seeds)
    frontier = set(seeds)
    for _ in range(depth):
        next_ids = set()
        for edge in projection["edges"]:
            a, b = edge["source"], edge["target"]
            if a in frontier and b in nodes:
                next_ids.add(b)
            if b in frontier and a in nodes:
                next_ids.add(a)
        frontier = next_ids - visited
        order.extend(sorted(frontier))
        visited.update(frontier)
    chosen = set(order[:limit])
    return {"nodes": [nodes[n] for n in order[:limit]],
            "edges": [e for e in projection["edges"]
                      if e["source"] in chosen and e["target"] in chosen],
            "matched_seeds": len(seeds), "reachable_nodes": len(order),
            "omitted_nodes": len(order) - len(chosen)}


def graph(n=12):
    a = fixture(n)
    a["hits"] = [{"phrase": "anchor", "id": "n0"},
                 {"phrase": "anchor", "id": f"n{n-1}"},
                 {"phrase": "literal_%", "id": "n1"}]
    a["nodes"][2]["work"] = "other"
    a["nodes"][3]["edition"] = "v2"
    a["edges"].extend([
        {"id": "cycle", "source": "n0", "target": "n4", "relation": "link"},
        {"id": "loop", "source": "n1", "target": "n1", "relation": "link"},
        {"id": "parallel", "source": "n0", "target": "n1", "relation": "link"}])
    return a


def check(store, a, phrase, depth, limit, work=None, edition=None):
    actual = query_projection(store, "a", a, phrase, depth=depth, limit=limit,
                              work=work, edition=edition)
    expected = reference(a, phrase, depth, limit, work, edition)
    assert {k: actual[k] for k in expected} == expected
    assert actual["scope"] == "structural_projection_only"
    assert not actual["semantic_verified"] and not actual["production_approved"]


@pytest.mark.parametrize("depth", range(4))
@pytest.mark.parametrize("limit", [1, 3, 128])
def test_parity_filters_cycles_and_literal_hits(tmp_path, depth, limit):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = graph()
    store.save("a", a)
    for phrase in ("anchor", "literal_%", "literal_X", "missing"):
        for work, edition in ((None, None), ("w", None), (None, "v1"), ("w", "v1")):
            check(store, a, phrase, depth, limit, work, edition)


@pytest.mark.parametrize("options", [
    {"depth": -1}, {"depth": 4}, {"depth": True},
    {"limit": 0}, {"limit": 129}, {"limit": False},
    {"work": ""}, {"edition": 1},
])
def test_reject_invalid_options(tmp_path, options):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = graph()
    store.save("a", a)
    with pytest.raises(ValueError):
        query_projection(store, "a", a, "anchor", **options)


def test_restart_replacement_and_slot_isolation(tmp_path):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a, b = graph(), graph(8)
    revision = store.save("a", a)
    store.save("b", b)
    store = GraphProjectionStorage(path)
    check(store, a, "anchor", 3, 128)
    store.save("a", b, expected_digest=revision)
    with pytest.raises(ValueError, match="stale or corrupt"):
        query_projection(store, "a", a, "anchor")
    check(store, b, "anchor", 3, 128)
    assert query_projection(store, "b", b, "anchor") == query_projection(store, "a", b, "anchor")
    with pytest.raises(KeyError):
        query_projection(store, "missing", b, "anchor")


@pytest.mark.parametrize("sql", [
    "DELETE FROM edges WHERE slot='a'",
    "DELETE FROM hits WHERE slot='a'",
    "UPDATE nodes SET work='wrong' WHERE slot='a'",
    "UPDATE snapshots SET digest='wrong' WHERE slot='a'",
])
def test_tampered_rows_rejected_even_for_missing_phrase(tmp_path, sql):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a = graph()
    store.save("a", a)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(sql)
    with pytest.raises(ValueError, match="stale or corrupt"):
        query_projection(store, "a", a, "missing")


def test_validation_and_navigation_share_read_transaction(tmp_path, monkeypatch):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a = graph()
    store.save("a", a)
    read = store._read_rows

    def during_read(db, slot):
        rows = read(db, slot)
        assert db.in_transaction
        with closing(sqlite3.connect(path, timeout=0)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("DELETE FROM hits WHERE slot='a'")
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                writer.commit()
            writer.rollback()
        return rows

    monkeypatch.setattr(store, "_read_rows", during_read)
    check(store, a, "anchor", 3, 128)


@pytest.mark.parametrize("n", [100, 1000, 4096])
def test_scale_and_no_mutation(tmp_path, n):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = graph(n)
    a["hits"] = [{"phrase": "all", "id": node["id"]} for node in a["nodes"]]
    original = copy.deepcopy(a)
    store.save("a", a)
    check(store, a, "all", 3, 128)
    assert a == original
