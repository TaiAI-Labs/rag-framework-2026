"""Synthetic structural fixtures only; no reviewed book-quality claim."""
import copy
import os
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from src.books.graph_projection_storage import GraphProjectionStorage


def fixture(n=3):
    return {"nodes": [{"id": f"n{i}", "work": "w", "edition": "v1", "text": f"Text {i}"}
                      for i in range(n)],
            "edges": [{"id": f"e{i}", "source": f"n{i}", "target": f"n{i+1}", "relation": "link"}
                      for i in range(n-1)],
            "hits": [{"phrase": "Text", "id": f"n{i}"} for i in range(n)]}


def test_roundtrip_restart_cas_and_slot_isolation(tmp_path):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a, b = fixture(), fixture(2)
    revision = store.save("a", a)
    store.save("b", b)
    reopened = GraphProjectionStorage(path)
    result = reopened.load("a", a)
    assert result["digest"] == revision
    assert result["projection"] == a
    assert not result["semantic_verified"] and not result["production_approved"]
    with pytest.raises(ValueError, match="revision conflict"):
        reopened.save("a", b)
    new = reopened.save("a", b, expected_digest=revision)
    assert new != revision
    assert reopened.load("a", b)["projection"] == b
    assert reopened.load("b", b)["projection"] == b
    with pytest.raises(ValueError, match="stale or corrupt"):
        reopened.load("a", a)
    with pytest.raises(KeyError):
        reopened.load("missing", a)


@pytest.mark.parametrize("damage", ["node", "edge", "hit", "duplicate_edge", "duplicate_hit",
                                    "extra", "type", "too_many"])
def test_reject_invalid_structure(tmp_path, damage):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = fixture()
    if damage == "node":
        a["nodes"].append(a["nodes"][0])
    elif damage == "edge":
        a["edges"][0]["target"] = "absent"
    elif damage == "hit":
        a["hits"][0]["id"] = "absent"
    elif damage == "duplicate_edge":
        a["edges"].append(a["edges"][0])
    elif damage == "duplicate_hit":
        a["hits"].append(a["hits"][0])
    elif damage == "extra":
        a["semantic_verified"] = True
    elif damage == "type":
        a["nodes"][0]["text"] = False
    else:
        a = fixture(4097)
    with pytest.raises(ValueError):
        store.save("a", a)
    with pytest.raises(KeyError):
        store.load("a", fixture())


@pytest.mark.parametrize("sql", [
    "UPDATE nodes SET payload='{}' WHERE slot='a'",
    "DELETE FROM edges WHERE slot='a'",
    "DELETE FROM hits WHERE slot='a'",
    "UPDATE snapshots SET payload='{}' WHERE slot='a'",
])
def test_detect_corruption_without_silent_repair(tmp_path, sql):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a = fixture()
    revision = store.save("a", a)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(sql)
    with pytest.raises(ValueError):
        store.load("a", a)
    with pytest.raises(ValueError):
        store.save("a", fixture(2), expected_digest=revision)
    with pytest.raises(ValueError):
        store.load("a", a)


def test_transaction_rollback(tmp_path, monkeypatch):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = fixture()
    revision = store.save("a", a)
    original = store._write_rows

    def fail(db, slot, old, new):
        original(db, slot, old, new)
        raise RuntimeError("injected failure")

    monkeypatch.setattr(store, "_write_rows", fail)
    with pytest.raises(RuntimeError, match="injected"):
        store.save("a", fixture(2), expected_digest=revision)
    assert store.load("a", a)["digest"] == revision


def test_process_crash_rolls_back(tmp_path):
    path = tmp_path / "graph.sqlite"
    store = GraphProjectionStorage(path)
    a = fixture()
    revision = store.save("a", a)
    child = """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("PRAGMA journal_mode=DELETE")
db.execute("PRAGMA synchronous=FULL")
db.execute("BEGIN IMMEDIATE")
db.execute("DELETE FROM nodes WHERE slot='a'")
db.execute("DELETE FROM snapshots WHERE slot='a'")
os._exit(17)
"""
    completed = subprocess.run([sys.executable, "-c", child, str(path)], check=False, timeout=15)
    assert completed.returncode == 17
    assert GraphProjectionStorage(path).load("a", a)["digest"] == revision


def test_expected_projection_required_and_not_mutated(tmp_path):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = fixture()
    before = copy.deepcopy(a)
    store.save("a", a)
    result = store.load("a", a)
    result["projection"]["nodes"].clear()
    assert a == before
    assert store.load("a", a)["projection"] == before
    with pytest.raises(TypeError):
        store.load("a")


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode enforcement")
def test_private_file_and_symlink(tmp_path):
    path = tmp_path / "graph.sqlite"
    GraphProjectionStorage(path)
    assert path.stat().st_mode & 0o077 == 0
    link = tmp_path / "link.sqlite"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        GraphProjectionStorage(link)
    path.chmod(0o644)
    with pytest.raises(ValueError):
        GraphProjectionStorage(path)


@pytest.mark.parametrize("n", [100, 1000, 4096])
def test_bounded_scale_exact_parity(tmp_path, n):
    store = GraphProjectionStorage(tmp_path / "graph.sqlite")
    a = fixture(n)
    revision = store.save("scale", a)
    assert store.load("scale", a)["projection"] == a
    reduced = fixture(n//2)
    store.save("scale", reduced, expected_digest=revision)
    assert store.load("scale", reduced)["projection"] == reduced
