"""Synthetic structural A/B; never a semantic quality benchmark."""
import argparse
import json
from pathlib import Path
import statistics
import tempfile
import time

from scripts.graph_projection_reference import cases, fixture, reference
from src.books.graph_projection_query import ProjectionQuerySession
from src.books.graph_projection_storage import GraphProjectionStorage


def metrics(values):
    return {"p50_ms": statistics.median(values),
            "p95_ms": statistics.quantiles(values, n=20, method="inclusive")[18],
            "total_ms": sum(values)}


def run(n):
    graph = fixture(n)
    baseline, indexed = [], []
    with tempfile.TemporaryDirectory() as temp:
        store = GraphProjectionStorage(Path(temp) / "graph.sqlite")
        t = time.perf_counter()
        store.save("scale", graph)
        save_ms = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        with ProjectionQuerySession(store, "scale", graph) as session:
            open_ms = (time.perf_counter() - t) * 1000
            for opts in cases():
                t = time.perf_counter()
                expected = reference(graph, **opts)
                baseline.append((time.perf_counter() - t) * 1000)
                t = time.perf_counter()
                actual = session.retrieve(**opts)
                indexed.append((time.perf_counter() - t) * 1000)
                if actual != expected:
                    raise ValueError("Structural query parity failure")
    return {"nodes": n, "edges": len(graph["edges"]), "queries": len(indexed),
            "exact_parity": True, "save_ms": save_ms, "validated_open_ms": open_ms,
            "reference": metrics(baseline), "indexed": metrics(indexed),
            "scope": "synthetic_structural_only", "semantic_verified": False,
            "production_approved": False, "passed": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--nodes", type=int, choices=(100, 1000, 4096), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = json.dumps(run(args.nodes), indent=2, allow_nan=False)
    args.out.write_text(data + "\n", encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
