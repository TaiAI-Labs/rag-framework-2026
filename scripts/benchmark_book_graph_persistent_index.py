"""Same-runner synthetic persistent index versus in-memory session."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.books.book_graph_index import IndexedGraphSession
from src.books.book_graph_persistent_index import PersistentGraphStore
from tests.test_book_knowledge_graph import fixture


def main():
    args = fixture()
    queries = [{"phrase": p, "depth": d, "limit": k}
               for p in args[1] for d in range(4) for k in (1, 128)] * 10
    with TemporaryDirectory() as root:
        store = PersistentGraphStore(Path(root) / "graph.db")
        start = perf_counter()
        initial = store.save_with_stats("suite", *args)
        build = perf_counter() - start
        timings, outputs = {}, []
        for name, open_session in (
            ("memory", lambda: IndexedGraphSession(store, "suite", *args)),
            ("persistent", lambda: store.session("suite", *args)),
        ):
            start = perf_counter()
            with open_session() as session:
                setup = perf_counter() - start
                start = perf_counter()
                outputs.append([session.retrieve(**q) for q in queries])
                timings[name] = {"setup_seconds": setup, "query_seconds": perf_counter() - start}
        noop = store.save_with_stats("suite", *args, expected_digest=initial["digest"])
        mismatches = sum(a != b for a, b in zip(*outputs, strict=True))
        print(json.dumps({"queries": len(queries), "mismatches": mismatches,
                          "build_seconds": build, "timings": timings,
                          "noop_rows": noop["rows"], "scope": "synthetic_small_graph"}))
        if mismatches or any(r["inserted"] or r["updated"] or r["deleted"]
                             for r in noop["rows"].values()):
            raise RuntimeError("Graph index gate failed")


if __name__ == "__main__":
    main()
