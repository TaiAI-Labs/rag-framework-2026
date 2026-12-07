"""Matched disk/RAM graph diagnostic on authored synthetic data; no SLA."""
import argparse
import copy
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.books.book_graph_disk_query import DiskGraphSession
from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


def measure(factory, queries, expected):
    start = perf_counter()
    with factory() as session:
        setup = perf_counter() - start
        durations, mismatches = [], 0
        for query, truth in zip(queries, expected, strict=True):
            start = perf_counter()
            result = session.retrieve(**query)
            durations.append((perf_counter() - start) * 1000)
            mismatches += result != truth
    return {"setup_ms": setup * 1000, "query_total_ms": sum(durations),
            "p95_ms": sorted(durations)[(95 * len(durations) + 99) // 100 - 1],
            "mismatches": mismatches}


def run(root):
    args = fixture()
    store = PersistentGraphStore(Path(root) / "graph.db")
    digest = store.save("suite", *args)
    queries = [{"phrase": p, "depth": d, "limit": k}
               for p in args[1] for d in range(4) for k in (1, 128)] * 10
    expected = [store.retrieve("suite", *args, **q) for q in queries]
    factories = {"ram": lambda: store.open_session("suite", *args),
                 "disk": lambda: DiskGraphSession(store, "suite", *args)}
    rounds = []
    for order in (("ram", "disk"), ("disk", "ram"), ("ram", "disk")):
        rounds.append({mode: measure(factories[mode], queries, expected) for mode in order})
    # A held read transaction must prevent a concurrent commit under DELETE
    # journal mode. Use a separate connection with a bounded busy timeout.
    changed = copy.deepcopy(args)
    changed[2]["reviews"]["fixture-2"]["claims"][1]["labels"] = {
        "C1.K1": "uncertain", "C1.K2": "uncertain"}
    store_result = store.retrieve("suite", *args, phrase="nguồn nước")
    blocked = False
    with DiskGraphSession(store, "suite", *args) as reader:
        with closing(sqlite3.connect(store.path, timeout=0.1)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            writer.execute("UPDATE snapshots SET digest=? WHERE slot=?", ("probe", "suite"))
            try:
                writer.commit()
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
                blocked = True
                writer.rollback()
        unchanged = reader.digest == digest and reader.retrieve(phrase="nguồn nước") == store_result
    # Verify exact rollback against original sources and commit after closing.
    restored = store.load("suite", *args)["audit_digest"] == digest
    new_digest = store.save("suite", *changed, expected_digest=digest)
    with DiskGraphSession(store, "suite", *changed) as reader:
        updated = new_digest != digest and len(reader.retrieve(phrase="nguồn nước")["nodes"]) == 2
    mismatches = sum(row["mismatches"] for trial in rounds for row in trial.values())
    return {"scope": "synthetic_small_graph_matched_queries", "queries_per_mode_per_round": len(queries),
            "rounds": rounds, "mismatches": mismatches, "writer_blocked": blocked,
            "reader_unchanged": unchanged, "rollback_verified": restored,
            "write_after_close": updated, "production_approved": False,
            "passed": mismatches == 0 and blocked and unchanged and restored and updated}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory() as root:
        report = run(root)
    data = json.dumps(report, indent=2, allow_nan=False)
    args.out.write_text(data, encoding="utf-8")
    print(data)
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
