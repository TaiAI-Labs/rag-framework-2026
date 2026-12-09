"""Synthetic structural query parity and measured wall-clock timings."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.books.graph_projection_query import query_projection
from src.books.graph_projection_storage import GraphProjectionStorage
from tests.test_graph_projection_query import graph, reference


def run():
    cases = []
    for n in (100, 1000, 4096):
        with TemporaryDirectory() as root:
            store = GraphProjectionStorage(Path(root) / "graph.sqlite")
            a = graph(n)
            a["hits"].extend({"phrase": "all", "id": node["id"]} for node in a["nodes"])
            store.save("a", a)
            queries = [(phrase, depth, limit) for phrase in ("anchor", "all", "missing")
                       for depth in (0, 1, 3) for limit in (1, 128)]
            sql_seconds = ref_seconds = 0.0
            mismatches = 0
            for phrase, depth, limit in queries:
                start = perf_counter()
                expected = reference(a, phrase, depth, limit)
                ref_seconds += perf_counter() - start
                start = perf_counter()
                actual = query_projection(store, "a", a, phrase, depth=depth, limit=limit)
                sql_seconds += perf_counter() - start
                mismatches += {k: actual[k] for k in expected} != expected
            cases.append({"nodes": n, "queries": len(queries), "mismatches": mismatches,
                          "sqlite_seconds_including_full_validation": sql_seconds,
                          "reference_seconds_excluding_validation": ref_seconds})
    return {"scope": "synthetic_structural_query", "cases": cases,
            "passed": all(c["mismatches"] == 0 for c in cases),
            "semantic_verified": False, "production_approved": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = run()
    text = json.dumps(report, indent=2)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
