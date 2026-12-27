"""Synthetic server-Qdrant retrieval load benchmark, isolated CI only.

No real model, LLM, external corpus or production endpoint. Each worker
creates and cleans up its own uniquely named collection on a local service.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import uuid

import numpy as np
from langchain_core.documents import Document

from scripts.process_memory import peak_rss
from scripts.qdrant_query_trace import trace_queries
from scripts.qdrant_transport_diagnostics import benchmark_transport, error_summary, transport_metadata
from src.core.adaptive_hybrid import plan_hybrid
from src.core.embeddings import DocumentCachedEmbeddings, QueryCachedEmbeddings
from src.core.retriever import RetrieverManager
from src.core.vector_store import VectorStoreManager, delete_qdrant_collection
from tests.fakes import HashEmbeddings

URL = "http://127.0.0.1:6333"
LEVELS = (1, 5, 10, 20)
MODES = ("legacy", "combined", "legacy_guarded", "combined_guarded")
ROUTES = ("short", "lexical", "balanced", "broad")


def require_ci():
    if os.environ.get("RAG_LOAD_TEST_ISOLATED") != "1" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Requires an isolated GitHub Actions Qdrant service")
    if os.environ.get("QDRANT_API_KEY"):
        raise RuntimeError("Never run with production credentials")


def run_level(retriever, cases, workers, *, capture=None):
    failure_lock = threading.Lock()

    def query(case):
        question, target, group = case
        start = time.perf_counter()
        try:
            docs = retriever.hybrid_search(question, k=5, filter={"group": group})
        except Exception as exc:
            # Synthetic CI only: never emit query or exception message here.
            failure = {"workers": workers, "route": plan_hybrid(question, 5).route,
                       "elapsed_ms": (time.perf_counter()-start)*1000, **error_summary(exc)}
            # Preserve one JSON record per line even on simultaneous failures.
            with failure_lock:
                print("RAG_LOAD_FAILURE " + json.dumps(failure), file=sys.stderr, flush=True)
            raise
        elapsed = (time.perf_counter() - start) * 1000
        ids = [d.metadata["source"] for d in docs]
        valid = 0 < len(docs) <= 5 and all(d.metadata["group"] == group for d in docs)
        return elapsed, target in ids, valid, plan_hybrid(question, 5).route, ids if capture is not None else None
    run = query
    if os.getenv("RAG_BENCHMARK_CONNECTION_TRACE") == "1":
        from scripts.qdrant_connection_trace import measured_case

        def run(case):
            with measured_case(workers, plan_hybrid(case[0], 5).route):
                return query(case)

    # One warmup per query outside measurement; repeat the same workload at each level.
    # The existing query-vector LRU is warm for both engines.
    wall = time.perf_counter()
    cpu = time.process_time()
    with ThreadPoolExecutor(max_workers=workers) as executor:
        rows = list(executor.map(run, cases))
    seconds = time.perf_counter() - wall
    if capture is not None:
        capture([r[4] for r in rows])
    times = [r[0] for r in rows]
    by_route = {}
    for route in ROUTES:
        subset = [r for r in rows if r[3] == route]
        if not subset:
            raise RuntimeError("Missing route measurement")
        by_route[route] = {"queries": len(subset),
                           "target_recall_at_5": sum(r[1] for r in subset) / len(subset)}
    return {"workers": workers, "queries": len(rows), "wall_seconds": seconds,
            "by_route": by_route,
            "client_cpu_seconds": time.process_time() - cpu,
            "throughput_qps": len(rows) / seconds,
            "p50_ms": float(np.percentile(times, 50)),
            "p95_ms": float(np.percentile(times, 95)),
            "p99_ms": float(np.percentile(times, 99)),
            "target_recall_at_5": sum(r[1] for r in rows) / len(rows),
            "invalid_results": sum(not r[2] for r in rows),
            "peak_client_rss_bytes": peak_rss()}


def _phase_failure(phase, exc):
    print("RAG_LOAD_PHASE_FAILURE " + json.dumps({
        "phase": phase, **error_summary(exc),
    }), file=sys.stderr, flush=True)


@contextmanager
def worker_lifecycle(store, client, name):
    """Keep the primary error and attempt both cleanup steps exactly once.

    A completed measurement is diagnostic-only if cleanup fails. Never turn
    a cleanup failure into a successful worker or retry a remote operation.
    """
    state = {"phase": "ingestion", "report": None}
    primary = None
    try:
        yield state
    except BaseException as exc:
        primary = exc
        _phase_failure(state["phase"], exc)
        raise
    finally:
        cleanup_error = None
        try:
            delete_qdrant_collection(client, name)
        except BaseException as exc:
            cleanup_error = exc
            _phase_failure("delete_collection", exc)
        finally:
            try:
                store.close()
            except BaseException as exc:
                _phase_failure("close_store", exc)
                if cleanup_error is None:
                    cleanup_error = exc
        if cleanup_error is not None:
            if state["report"] is not None:
                print("RAG_LOAD_COMPLETED_MEASUREMENT " + json.dumps(state["report"]),
                      file=sys.stderr, flush=True)
            if primary is None:
                raise cleanup_error


def parse_worker_failure(stderr, mode, size, returncode):
    """Preserve bounded structured diagnostics, never accept partial results."""
    result = {"mode": mode, "reason": "worker_failed", "returncode": returncode,
              "request_diagnostics": [], "phase_diagnostics": []}
    for line in stderr.splitlines():
        if line.startswith("RAG_LOAD_FAILURE ") and len(result["request_diagnostics"]) < 80:
            result["request_diagnostics"].append(json.loads(line.removeprefix("RAG_LOAD_FAILURE ")))
        elif line.startswith("RAG_LOAD_PHASE_FAILURE ") and len(result["phase_diagnostics"]) < 8:
            result["phase_diagnostics"].append(json.loads(line.removeprefix("RAG_LOAD_PHASE_FAILURE ")))
        elif line.startswith("RAG_LOAD_COMPLETED_MEASUREMENT "):
            raw = line.removeprefix("RAG_LOAD_COMPLETED_MEASUREMENT ")
            if len(raw) > 65536 or "completed_measurement" in result:
                raise ValueError("Invalid completed diagnostic")
            row = json.loads(raw)
            if (row.get("mode") != mode or row.get("documents") != size
                    or [level.get("workers") for level in row.get("levels", [])] != list(LEVELS)):
                raise ValueError("Invalid completed diagnostic coverage")
            result["completed_measurement"] = row
    return result


def worker(mode, size, *, resource_arm=None, paired_engine=None, group_probe=None):
    require_ci()
    os.environ["RAG_DISABLE_DOTENV"] = "1"
    combined = mode.startswith("combined")
    guarded = mode.endswith("_guarded")
    engine = "compact" if combined else "legacy"
    adaptive, document_cache = combined, combined
    phases = []
    if group_probe is not None and (not paired_engine or size != 100000
                                    or os.getenv("RAG_PAIRED_CPU") != "1"):
        raise ValueError("Group index diagnostic requires the paired 100k CPU workload")
    if paired_engine is not None:
        from scripts.retrieval_resource_profile import snapshot
        if (mode != "combined_guarded" or size not in (10000, 100000)
                or paired_engine not in ("compact", "packed") or resource_arm is not None):
            raise ValueError("Invalid paired server workload")
        engine = paired_engine
    if resource_arm is not None:
        from scripts.retrieval_resource_profile import configuration, snapshot
        if size != 100000 or mode != "legacy_guarded":
            raise ValueError("Resource profile requires the fixed guarded 100k workload")
        settings = configuration(resource_arm)
        engine = settings["bm25_engine"]
        adaptive = settings["adaptive"]
        document_cache = settings["document_cache"]
        guarded = True

    monitor = None

    def measure(phase):
        if resource_arm is not None or paired_engine is not None:
            phases.append(snapshot(phase))
        if monitor is not None:
            monitor.sample(phase)

    measure("start")
    os.environ["RAG_BM25_ENGINE"] = engine
    os.environ["RAG_ADAPTIVE_HYBRID"] = "on" if adaptive else "off"
    os.environ["RAG_LEXICAL_COVERAGE"] = "on" if guarded else "off"
    inner = HashEmbeddings(dim=64)
    wrapped = DocumentCachedEmbeddings(inner) if document_cache else QueryCachedEmbeddings(inner)
    manager = SimpleNamespace(embeddings=wrapped, embed_query=wrapped.embed_query,
                              embed_documents=wrapped.embed_documents)
    name = "load_test_" + uuid.uuid4().hex
    store = VectorStoreManager("qdrant", manager, collection_name=name, url=URL)
    docs = [Document(page_content=f"mahoso{i:06d} tai lieu nghien cuu nhom {i % 100} phan loai",
                     metadata={"source": f"doc-{i}", "group": i % 100})
            for i in range(size)]
    # Distinct alphabetic tokens exercise short, lexical, balanced and broad routes.
    def alpha(i):
        letters = []
        for _ in range(5):
            letters.append(chr(97 + i % 26))
            i //= 26
        return "hoso" + "".join(letters)
    for i, doc in enumerate(docs):
        doc.page_content += " " + alpha(i)
    cases = []
    for j in range(80):
        i = (j * 7919 + 17) % size
        token = alpha(i)
        question = (token if j % 4 == 0 else f'Tim "{token}"' if j % 4 == 1
                    else f"Tai lieu nghien cuu co {token} la gi" if j % 4 == 2
                    else f"So sanh tai lieu {token} va cac tai lieu khac trong nhom")
        cases.append((question, f"doc-{i}", i % 100))
    routes = {}
    for question, _, _ in cases:
        route = plan_hybrid(question, 5).route
        routes[route] = routes.get(route, 0) + 1
    if set(routes) != {"short", "lexical", "balanced", "broad"}:
        raise RuntimeError("Missing synthetic route coverage")
    client = store.store.client
    with worker_lifecycle(store, client, name) as lifecycle, trace_queries(client, name, mode):
        measure("corpus_ready")
        measure_level = run_level
        if group_probe is not None:
            from functools import partial
            lifecycle["phase"] = "payload_schema"
            monitor = group_probe.prepare(client, name)
            measure_level = partial(run_level, capture=group_probe.capture)
            lifecycle["phase"] = "ingestion"
        elif paired_engine is not None and size == 100000 and os.getenv("RAG_PAIRED_CPU") == "1":
            from scripts.packed_server_state import ServerState
            monitor = ServerState(client, name)
        start = time.perf_counter()
        for offset in range(0, size, 512):
            batch = docs[offset:offset+512]
            store.add_documents(batch, ids=[str(i) for i in range(offset, offset+len(batch))])
        lifecycle["phase"] = "corpus_count"
        if client.count(name, exact=True).count != size:
            raise RuntimeError("Incomplete synthetic corpus")
        ingest_seconds = time.perf_counter() - start
        measure("ingested")
        lifecycle["phase"] = "lexical_build"
        start = time.perf_counter()
        retriever = RetrieverManager(store, embeddings=manager, documents=docs, use_hybrid=True)
        build_seconds = time.perf_counter() - start
        measure("lexical_built")
        from src.core.lexical_coverage import protected_lexical_document

        # Diagnose the unchanged workload outside timed measurements.
        # Compare the filtered lexical leader with dense candidate coverage.
        lifecycle["phase"] = "channel_diagnostics_and_warmup"
        diagnostics = {route: {"queries": 0, "lexical_top1_hits": 0,
                               "strong_lexical_target_hits": 0, "dense_candidate_hits": 0}
                       for route in ROUTES}
        groups = {group: np.array([i for i in range(group, size, 100)], dtype=np.intp)
                  for group in range(100)}
        for question, target, group in cases:
            plan = plan_hybrid(question, 5)
            depth = plan.candidate_k if adaptive else 10
            row = diagnostics[plan.route]
            row["queries"] += 1
            scores = retriever._bm25_scores(question)
            indices = groups[group]
            ranked = indices[np.argsort(scores[indices])[::-1][:2]]
            lexical = [(docs[i], scores[i]) for i in ranked]
            row["lexical_top1_hits"] += int(lexical[0][0].metadata["source"] == target)
            protected = protected_lexical_document(lexical, 5)
            row["strong_lexical_target_hits"] += int(
                protected is not None and protected.metadata["source"] == target)
            dense = store.similarity_search_with_score(question, k=depth, filter={"group": group})
            row["dense_candidate_hits"] += int(any(doc.metadata["source"] == target for doc, _ in dense))
            retriever.hybrid_search(question, k=5, filter={"group": group})
        measure("warmed")
        levels = []
        for n in LEVELS:
            lifecycle["phase"] = f"query_level_{n}"
            levels.append(measure_level(retriever, cases, n))
            measure(f"query_{n}")
        lifecycle["phase"] = "report_assembly"
        report = {"mode": mode, "documents": size, "route_counts": routes,
                "embedding": "synthetic_hash_64d", "ingest_seconds": ingest_seconds,
                "lexical_build_seconds": build_seconds, "levels": levels,
                "channel_diagnostics": diagnostics,
                "peak_client_rss_bytes": peak_rss(),
                "document_cache": wrapped.document_cache_stats() if document_cache else None}
        if resource_arm is not None:
            report.update(resource_arm=resource_arm, resource_configuration=settings,
                          resource_phases=phases)
        if paired_engine is not None:
            from scripts.packed_server_probe import probe
            report.update(resource_phases=phases, engine=retriever._bm25_engine)
            if size == 100000:
                from scripts.packed_latency import profile
                lifecycle["phase"] = "20_worker_attribution"
                report["latency"] = profile(retriever, cases, client, measure_level, monitor)
                if monitor is not None:
                    report["server_state"] = monitor.report
            if group_probe is not None:
                lifecycle["phase"] = "payload_verification"
                report["payload"] = group_probe.finish(store, client, name)
            lifecycle["phase"] = "paired_parity_and_refresh"
            report["probe"] = probe(retriever, cases, docs, store, manager, client, name)
        lifecycle["report"] = report
        return report


def _recall_hits(recall, queries):
    """Reject impossible counts rather than silently comparing malformed metrics."""
    if type(recall) not in (int, float) or not 0 <= recall <= 1:
        raise ValueError("Invalid recall")
    hits = recall * queries
    rounded = round(hits)
    if abs(hits - rounded) > 1e-9:
        raise ValueError("Recall does not represent an integer hit count")
    return rounded


def evaluate_reports(reports, size):
    """Retain the failed original comparison and require repaired candidates.

    No change to the corpus, query labels, embeddings, or original thresholds.
    The new gate is for guarded legacy vs guarded combined, with an absolute
    80% floor for BOTH engines overall and for every route. Original failures
    remain explicit in the report; they are not repaired by relabeling them.
    """
    original_failures, failures = [], []
    if type(size) is not int or size not in (10000, 50000, 100000):
        raise ValueError("Invalid corpus size")
    if not isinstance(reports, dict) or set(reports) != set(MODES):
        raise ValueError("Incomplete or unexpected mode coverage")
    for mode in MODES:
        report = reports[mode]
        if (report.get("mode") != mode or type(report.get("documents")) is not int
                or report["documents"] != size):
            raise ValueError("Mismatched worker report identity")
        rows = report["levels"]
        if [r["workers"] for r in rows] != list(LEVELS):
            raise ValueError("Incomplete load levels")
        for row in rows:
            if (type(row["workers"]) is not int or type(row["queries"]) is not int
                    or row["queries"] != 80 or set(row["by_route"]) != set(ROUTES)):
                raise ValueError("Incomplete query coverage")
            if any(type(r["queries"]) is not int or r["queries"] != 20
                   for r in row["by_route"].values()):
                raise ValueError("Incomplete route coverage")
            overall_hits = _recall_hits(row["target_recall_at_5"], row["queries"])
            route_hits = sum(_recall_hits(r["target_recall_at_5"], r["queries"])
                             for r in row["by_route"].values())
            if overall_hits != route_hits:
                raise ValueError("Inconsistent aggregate recall")
            invalid = row["invalid_results"]
            if type(invalid) is not int or not 0 <= invalid <= row["queries"]:
                raise ValueError("Invalid result count")
            if invalid:
                failures.append({"mode": mode, "workers": row["workers"], "reason": "invalid results"})
    for a, b, c, d in zip(*(reports[mode]["levels"] for mode in MODES)):
        worker_count = a["workers"]
        x, y = a["target_recall_at_5"], b["target_recall_at_5"]
        if x < 0.8 or y < x - 0.05 - 1e-9:
            original_failures.append({"workers": worker_count, "legacy": x, "combined": y})
        for route in ("overall", *ROUTES):
            x = c["target_recall_at_5"] if route == "overall" else c["by_route"][route]["target_recall_at_5"]
            y = d["target_recall_at_5"] if route == "overall" else d["by_route"][route]["target_recall_at_5"]
            if not (0.8 <= x <= 1 and 0.8 <= y <= 1 and y >= x - 0.05 - 1e-9):
                failures.append({"workers": worker_count, "route": route, "reason": "guarded recall",
                                 "legacy_guarded": x, "combined_guarded": y})
    return {"schema": 2, "scope": "synthetic_server_qdrant_warm_query_load",
            "documents": size, "reports": reports,
            "original_comparison_passed": not original_failures,
            "original_comparison_failures": original_failures,
            "acceptance_scope": "guarded_legacy_vs_guarded_combined_only",
            "failures": failures, "passed": not failures}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=int, choices=(10000, 50000, 100000), required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--worker", choices=MODES)
    from scripts.retrieval_resource_profile import ARMS
    parser.add_argument("--resource-arm", choices=tuple(ARMS))
    args = parser.parse_args()
    require_ci()
    if args.resource_arm is not None and args.worker != "legacy_guarded":
        parser.error("--resource-arm requires --worker legacy_guarded")
    if args.worker:
        # Application logging goes to stderr; only structured report on stdout.
        with benchmark_transport():
            print(json.dumps(worker(args.worker, args.documents, resource_arm=args.resource_arm)))
        return 0
    if not args.out:
        parser.error("--out required")
    reports = {}
    report = {"scope": "synthetic_server_qdrant_warm_query_load", "documents": args.documents,
              "passed": False, "reports": reports, "transport": transport_metadata(), "failures": []}
    try:
        for mode in MODES:
            try:
                completed = subprocess.run([sys.executable, "-m", "scripts.benchmark_retrieval_load",
                                            "--documents", str(args.documents), "--worker", mode],
                                           capture_output=True, text=True, timeout=1500)
                if completed.returncode:
                    print(completed.stderr[-8000:], file=sys.stderr)
                    report["failures"].append(parse_worker_failure(
                        completed.stderr, mode, args.documents, completed.returncode))
                    raise RuntimeError("Load worker failed")
                reports[mode] = json.loads(completed.stdout.strip().splitlines()[-1])
            except subprocess.TimeoutExpired:
                report["failures"].append({"mode": mode, "reason": "worker_timeout"})
                raise
        report = evaluate_reports(reports, args.documents)
        report["transport"] = transport_metadata()
    finally:
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
