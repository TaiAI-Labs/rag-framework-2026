"""Isolated synthetic mixed read/write acceptance using the actual RAG transaction API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import threading
from contextlib import ExitStack, contextmanager, nullcontext
import time
from types import SimpleNamespace
from unittest.mock import patch
import uuid

import numpy as np

from scripts.benchmark_retrieval_load import require_ci
from scripts.qdrant_connection_trace import mixed_case
from scripts.qdrant_query_trace import trace_queries
from scripts.qdrant_transport_diagnostics import benchmark_transport, error_summary, transport_metadata
from src.core.embeddings import DocumentCachedEmbeddings, QueryCachedEmbeddings
from src.core.vector_store import delete_qdrant_collection
from src.rag.advanced_rag import AdvancedRAG
from tests.fakes import HashEmbeddings


class TimedLock:
    """Benchmark-only wrapper; preserve underlying lock semantics."""
    def __init__(self, inner):
        self.inner = inner
        self.samples = {"read": [], "write": []}
        self.guard = threading.Lock()

    @contextmanager
    def measure(self, kind):
        start = time.perf_counter()
        try:
            with getattr(self.inner, kind)():
                acquired = time.perf_counter()
                try:
                    yield
                finally:
                    held = time.perf_counter()-acquired
        finally:
            if "acquired" in locals():
                with self.guard:
                    self.samples[kind].append(((acquired-start)*1000, held*1000))

    def read(self):
        return self.measure("read")

    def write(self):
        return self.measure("write")

    def report(self):
        return {kind: {"samples": len(rows),
                       "wait_p95_ms": float(np.percentile([r[0] for r in rows], 95)),
                       "hold_p95_ms": float(np.percentile([r[1] for r in rows], 95))}
                for kind, rows in self.samples.items() if rows}


class PhaseProfiler:
    """Inclusive timings of selected writer phases; nested durations are not additive."""
    def __init__(self):
        self.samples = {}

    def instrument(self, obj, name, label):
        original = getattr(obj, name)

        def measured(*args, **kwargs):
            start = time.perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                self.samples.setdefault(label, []).append((time.perf_counter()-start)*1000)

        setattr(obj, name, measured)

    def report(self):
        return {label: {"calls": len(rows), "total_ms": sum(rows),
                        "p95_ms": float(np.percentile(rows, 95))}
                for label, rows in self.samples.items()}


def instrument_writer(rag):
    phases = PhaseProfiler()
    for method_name in ("_refresh_retriever", "_drop_matching", "_index_loaded_documents",
                 "_add_chunks_to_vector_store"):
        phases.instrument(rag, method_name, method_name)
    for method_name in ("delete", "persist"):
        phases.instrument(rag.vector_store, method_name, "vector_" + method_name)
    if rag._journal is None:
        raise RuntimeError("Transaction journal required")
    for method_name in ("begin", "commit"):
        phases.instrument(rag._journal, method_name, "journal_" + method_name)
    return phases


def settle_cycle(readers, writer, errors):
    """Observe all already-submitted operations before propagating a failure.

    No retries, cancellation, or success substitution. Preserve the first
    exception in read submission order, then writer, and retain both roles
    in the bounded diagnostic report even when a reader fails first.
    """
    reads = []
    writes = []
    primary = None
    for role, index, future in (
        [("reader", i, f) for i, f in enumerate(readers)] + [("writer", 0, writer)]
    ):
        try:
            result = future.result()
            if role == "reader":
                reads.append(result)
            else:
                writes.extend(result)
        except Exception as exc:
            if len(errors) < 32:
                errors.append({"role": role, "index": index, **error_summary(exc)})
            elif role == "writer":
                # Reserve visibility of writer failures when many readers fail.
                errors[-1] = {"role": role, "index": index, **error_summary(exc)}
            if primary is None:
                primary = exc
    if primary is not None:
        raise primary
    return reads, writes


def cleanup_mixed_run(client, rag, collection_name, primary, failure_report, context, measurement):
    """Attempt each cleanup once; retain original failure and reject dirty success."""
    cleanup_errors = []
    first_error = None
    for phase, operation in (
        ("delete_collection", lambda: delete_qdrant_collection(client, collection_name)),
        ("close_journal", rag.close_transaction_journal),
        ("close_store", rag.vector_store.close),
    ):
        try:
            operation()
        except BaseException as exc:
            cleanup_errors.append({"phase": phase, **error_summary(exc)})
            if first_error is None:
                first_error = exc
    if not cleanup_errors:
        return
    if failure_report is not None:
        diagnostic = {**context, "phase": "cleanup", "cleanup_errors": cleanup_errors,
                      "primary_failure_present": primary is not None, "passed": False}
        if measurement is not None:
            diagnostic["completed_measurement"] = measurement
        failure_report.append(diagnostic)
    if primary is None:
        raise first_error


def run(size, mode, cycles=1, readers_per_cycle=80, workers=4, failure_report=None):
    require_ci()
    guarded = mode in ("guarded", "optimized")
    os.environ.update(RAG_BM25_ENGINE="compact_prefix" if mode == "optimized" else ("compact" if guarded else "legacy"),
                      RAG_ADAPTIVE_HYBRID="on" if guarded else "off",
                      RAG_LEXICAL_COVERAGE="on")
    inner = HashEmbeddings(dim=64)
    wrapper = DocumentCachedEmbeddings(inner) if guarded else QueryCachedEmbeddings(inner)
    manager = SimpleNamespace(embeddings=wrapper, embed_documents=wrapper.embed_documents,
                              embed_query=wrapper.embed_query)
    collection_name = "mixed_" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as observers:
        with patch("src.rag.advanced_rag.EmbeddingsManager", return_value=manager):
            rag = AdvancedRAG(vector_store_provider="qdrant",
                              vector_store_url="http://127.0.0.1:6333",
                              collection_name=collection_name, transaction_journal_path=str(Path(tmp)/"undo.sqlite3"),
                              use_hybrid=True, use_reranking=False, use_document_cards=False,
                              use_graph=False, use_parent_context=False, use_cache=False)
        client = rag.vector_store.store.client
        phase = "ingest"
        cycle_index = None
        primary = measurement = None
        context = {"mode": mode, "chunks": size, "workers": workers,
                   "cycles": cycles, "readers_per_cycle": readers_per_cycle}
        lock = phases = None
        failures = []
        cycle_errors = []
        failure_guard = threading.Lock()
        try:
            connections = observers.enter_context(trace_queries(client, collection_name, mode))
            start = time.perf_counter()
            rag.add_texts([f"Tai lieu nghien cuu ma {i}" for i in range(size)],
                          [{"source": f"base-{i}", "group": "base"} for i in range(size)])
            if rag.num_chunks != size or client.count(collection_name, exact=True).count != size:
                raise RuntimeError("Incomplete initial corpus")
            ingest = time.perf_counter()-start
            lock = TimedLock(rag._index_lock)
            rag._index_lock = lock
            phases = instrument_writer(rag)
            path = Path(tmp)/"mutable.txt"
            def read(i, index=0):
                start = time.perf_counter()
                source = f"base-{i % size}"
                try:
                    with mixed_case(cycle_index, "reader", index) if connections else nullcontext():
                        docs = rag.retrieve(f"Tai lieu nghien cuu ma {i % size}", k=5,
                                            filter={"source": source})
                except Exception as exc:
                    with failure_guard:
                        if len(failures) < 32:
                            failures.append({"operation": "read", "elapsed_ms": (time.perf_counter()-start)*1000,
                                             **error_summary(exc)})
                    raise
                if not docs or any(d.metadata.get("source") != source for d in docs):
                    raise RuntimeError("Missing or cross-source read")
                return (time.perf_counter()-start)*1000

            def write(cycle):
                timings = []
                for version in range(cycle*3, cycle*3+3):
                    start = time.perf_counter()
                    path.write_text(f"Tai lieu cap nhat version {version}", encoding="utf-8")
                    rag.add_files({"mutable.txt": path}, source_root="mixed")
                    with mixed_case(cycle, "upsert_check", version % 3) if connections else nullcontext():
                        docs = rag.retrieve("Tai lieu cap nhat", k=5, filter={"source": "mixed/mutable.txt"})
                    if len(docs) != 1 or f"version {version}" not in docs[0].page_content:
                        raise RuntimeError("Stale or duplicate committed version")
                    timings.append((time.perf_counter()-start)*1000)
                if rag.delete_documents({"source": "mixed/mutable.txt"}) != 1:
                    raise RuntimeError("Delete mismatch")
                with mixed_case(cycle, "delete_check", 0) if connections else nullcontext():
                    if rag.retrieve("Tai lieu cap nhat", k=5, filter={"source": "mixed/mutable.txt"}):
                        raise RuntimeError("Deleted document still visible")
                return timings

            start = time.perf_counter()
            phase = "mixed_workload"
            reads, writes = [], []
            with ThreadPoolExecutor(max_workers=workers+1) as pool:
                for cycle in range(cycles):
                    cycle_index = cycle
                    barrier = threading.Barrier(2)
                    def start_write():
                        barrier.wait(timeout=30)
                        return write(cycle)
                    def first_read():
                        barrier.wait(timeout=30)
                        return read(cycle*7919)
                    writer = pool.submit(start_write)
                    readers = [pool.submit(first_read)]
                    readers.extend(pool.submit(read, (cycle*readers_per_cycle+i)*7919, i)
                                   for i in range(1, readers_per_cycle))
                    cycle_reads, cycle_writes = settle_cycle(readers, writer, cycle_errors)
                    reads.extend(cycle_reads)
                    writes.extend(cycle_writes)
            elapsed = time.perf_counter()-start
            cycle_index = None
            phase = "final_integrity"
            if rag.num_chunks != size or client.count(collection_name, exact=True).count != size or rag.index_recovery_required:
                raise RuntimeError("Final index integrity mismatch")
            measurement = {"mode": mode, "chunks": size, "reads": len(reads), "upserts": len(writes),
                    "deletes": cycles, "workers": workers, "cycles": cycles,
                    "lock_timings": lock.report(), "writer_phases": phases.report(), "ingest_seconds": ingest, "wall_seconds": elapsed,
                    "read_p95_ms": float(np.percentile(reads, 95)),
                    "write_and_verify_p95_ms": float(np.percentile(writes, 95)),
                    "passed": True}
            return measurement
        except BaseException as exc:
            primary = exc
            if failure_report is not None:
                details = {**context, "cycle_index": cycle_index,
                           "phase": phase, **error_summary(exc),
                           "index_recovery_required": rag.index_recovery_required,
                           "read_failures": failures, "cycle_errors": cycle_errors, "passed": False}
                if lock is not None:
                    details["lock_timings"] = lock.report()
                if phases is not None:
                    details["writer_phases"] = phases.report()
                try:
                    info = client.get_collection(collection_name)
                    details["collection_status"] = str(info.status)
                    details["points_count"] = info.points_count
                    details["indexed_vectors_count"] = info.indexed_vectors_count
                except Exception as diagnostic_error:
                    details["collection_probe_error"] = type(diagnostic_error).__name__
                failure_report.append(details)
            raise
        finally:
            cleanup_mixed_run(client, rag, collection_name, primary, failure_report,
                              context, measurement)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--documents", type=int, choices=(10000, 50000, 100000), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cycles", type=int, choices=(1, 5, 10), default=1)
    parser.add_argument("--readers-per-cycle", type=int, choices=(20, 80), default=80)
    parser.add_argument("--workers", type=int, choices=(4, 8), default=4)
    parser.add_argument("--optimization-ab", action="store_true")
    args = parser.parse_args()
    require_ci()
    report = {"scope": "synthetic_mixed_transaction_profile", "passed": False, "rows": [], "failures": [],
              "transport": transport_metadata()}
    try:
        for mode in (("guarded", "optimized") if args.optimization_ab else ("legacy", "guarded")):
            with benchmark_transport():
                report["rows"].append(run(args.documents, mode, args.cycles, args.readers_per_cycle, args.workers,
                                          failure_report=report["failures"]))
        if args.optimization_ab:
            baseline, candidate = report["rows"]
            ratio = candidate["writer_phases"]["_refresh_retriever"]["total_ms"] / baseline["writer_phases"]["_refresh_retriever"]["total_ms"]
            report["refresh_ratio"] = ratio
            report["passed"] = ratio <= 0.9 and candidate["read_p95_ms"] <= baseline["read_p95_ms"] * 1.2
        else:
            report["passed"] = True
    finally:
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
        print(json.dumps(report, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
