"""Synthetic repeated-query A/B; session construction measured separately."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.books.book_graph_index import IndexedGraphSession
from src.books.book_graph_store import GraphStore
from tests.test_book_knowledge_graph import fixture


def main():
    args = fixture()
    queries = [{"phrase": p, "depth": d, "limit": k}
               for p in args[1] for d in range(4) for k in (1, 128)] * 10
    with TemporaryDirectory() as root:
        store = GraphStore(Path(root) / "graph.db")
        store.save("suite", *args)
        start = perf_counter()
        baseline = [store.retrieve("suite", *args, **q) for q in queries]
        baseline_seconds = perf_counter() - start
        start = perf_counter()
        with IndexedGraphSession(store, "suite", *args) as session:
            setup = perf_counter() - start
            start = perf_counter()
            candidate = [session.retrieve(**q) for q in queries]
            indexed_seconds = perf_counter() - start
        mismatches = sum(a != b for a, b in zip(baseline, candidate, strict=True))
        print(json.dumps({"queries": len(queries), "mismatches": mismatches,
                          "baseline_seconds": baseline_seconds, "setup_seconds": setup,
                          "indexed_seconds": indexed_seconds,
                          "scope": "synthetic_point_in_time_repeated_queries"}))
        if mismatches:
            raise RuntimeError("Graph parity failed")


if __name__ == "__main__":
    main()
