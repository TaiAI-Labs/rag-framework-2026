"""Bounded HTTP observations for the two isolated synthetic Qdrant diagnostics."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
import threading
import time

from scripts.qdrant_transport_diagnostics import URL, error_summary

# Per collection. Retrieval runs 2 warmup requests and 4 measured requests per
# case. Mixed runs 80 reads, 3 upsert verifications and 1 delete check per cycle.
COUNTS = {"retrieval": 80 * 6, "mixed": 5 * 84}
# Qdrant inserts batches of 64, plus three single-document updates per mixed cycle.
UPSERT_COUNTS = {"retrieval": 157, "mixed": 1563 + 5 * 3}
MODES = {"retrieval": ("legacy", "combined", "legacy_guarded", "combined_guarded"),
         "mixed": ("guarded", "optimized")}
PREFIXES = {"retrieval": "load_test_", "mixed": "mixed_"}
MAX_QUERIES = 512
MAX_UPSERTS = 2048
MAX_STAGE_ERRORS = 3
MAX_UPSERT_ERRORS = 8
MAX_TRACE_BYTES = 512 * 1024
STAGES = ("connection.connect_tcp", "http11.send_request_headers", "http11.send_request_body",
          "http11.receive_response_headers", "http11.receive_response_body", "http11.response_closed")
ERRORS = ("ReadTimeout", "ReadError", "WriteTimeout", "WriteError", "ConnectTimeout", "ConnectError",
          "PoolTimeout", "RemoteProtocolError", "Other")


def trace_path(family, mode):
    if mode not in MODES[family]:
        raise ValueError("Invalid diagnostic mode")
    label = "optimization" if family == "mixed" else "retrieval"
    return Path(f"qdrant-{label}-report") / f"queries-{mode}.json"


def _error_fields(exc):
    chain = error_summary(exc)["chain"] if isinstance(exc, BaseException) else []
    return {"error": next((c["exception"] for c in chain if c["exception"] in ERRORS), "Other"),
            "errno": next((c["errno"] for c in chain if "errno" in c), None)}


class QueryTrace:
    """One middleware per disposable client. Keep no body, original headers or exception text."""

    def __init__(self, family, mode, collection, *, correlate_upserts=False):
        if (family not in MODES or mode not in MODES[family]
                or not re.fullmatch(PREFIXES[family] + r"[0-9a-f]{32}", collection)):
            raise ValueError("Invalid synthetic collection or mode")
        self._points = f"/collections/{collection}/points".encode("ascii")
        self._path = self._points + b"/query"
        self._lock = threading.Lock()
        self.report = {"schema": 3, "mode": mode, "collection": collection,
                       "upserts": {"attempts": 0, "failures": 0, "examples": []},
                       "queries": [], "overflow": False}
        if correlate_upserts:
            self.report["schema"] = 4
            self.report["upserts"].update(connect_started=0, with_stage_errors=0)

    def _send_upsert(self, request, send):
        writes = self.report["upserts"]
        with self._lock:
            writes["attempts"] += 1
            number = writes["attempts"]
            if number > MAX_UPSERTS:
                self.report["overflow"] = True
        if number > MAX_UPSERTS:
            return send(request)
        if self.report["schema"] == 4:
            row = self._observation(number)
            try:
                return self._send_observed(request, send, row, "rag-upsert")
            finally:
                with self._lock:
                    writes["connect_started"] += int(row["connect_started"])
                    writes["with_stage_errors"] += int(bool(row["stage_errors"]))
                    if row["status"] != 200:
                        writes["failures"] += 1
                        if len(writes["examples"]) < MAX_UPSERT_ERRORS:
                            writes["examples"].append(row)
        # Preserve untagged client-only v3 observations for older diagnostics.
        start = time.perf_counter_ns()
        problem = None
        try:
            response = send(request)
            if response.status_code != 200:
                problem = {"status": response.status_code, "error": None, "errno": None}
            return response
        except Exception as exc:
            problem = {"status": None, **_error_fields(exc)}
            raise
        finally:
            if problem is not None:
                problem.update(id=number, elapsed_us=(time.perf_counter_ns() - start) // 1000)
                with self._lock:
                    writes["failures"] += 1
                    if len(writes["examples"]) < MAX_UPSERT_ERRORS:
                        writes["examples"].append(problem)

    @staticmethod
    def _observation(number):
        return {"id": number, "connect_started": False, "stage_errors": [],
                "headers_start_us": None, "headers_wait_us": None,
                "error": None, "errno": None, "status": None}

    def __call__(self, request, send):
        if request.url.host != "127.0.0.1" or request.url.scheme != "http":
            return send(request)
        if request.method == "PUT" and request.url.raw_path.partition(b"?")[0] == self._points:
            return self._send_upsert(request, send)
        if request.method != "POST" or request.url.raw_path != self._path:
            return send(request)
        with self._lock:
            rows = self.report["queries"]
            full = len(rows) >= MAX_QUERIES
            if full:
                self.report["overflow"] = True
            else:
                row = self._observation(len(rows) + 1)
                rows.append(row)
        if full:
            return send(request)
        return self._send_observed(request, send, row, "rag-probe")

    def _send_observed(self, request, send, row, prefix):
        def observe(event, info):
            if event == "connection.connect_tcp.started":
                row["connect_started"] = True
            stage, _, kind = event.rpartition(".")
            if stage == "http11.receive_response_headers":
                offset = (time.perf_counter_ns() - start) // 1000
                if kind == "started":
                    row["headers_start_us"] = offset
                elif kind in ("complete", "failed") and row["headers_start_us"] is not None:
                    row["headers_wait_us"] = offset - row["headers_start_us"]
            if kind == "failed" and stage in STAGES:
                # HTTP/1.1 can continue reading after a write error. Keep the
                # ordering even when a later read produces the exception.
                if len(row["stage_errors"]) < MAX_STAGE_ERRORS:
                    row["stage_errors"].append({"stage": stage, **_error_fields(info.get("exception"))})
                else:
                    with self._lock:
                        self.report["overflow"] = True

        # Actix already logs User-Agent. The ID is local to this random collection.
        request.headers["User-Agent"] = f"{prefix}/{row['id']}"
        request.extensions.setdefault("trace", observe)
        row["started_unix_us"] = time.time_ns() // 1000
        start = time.perf_counter_ns()
        try:
            response = send(request)
            row["status"] = response.status_code
            return response
        except Exception as exc:
            row.update(_error_fields(exc))
            raise
        finally:
            row["elapsed_us"] = (time.perf_counter_ns() - start) // 1000


@contextmanager
def trace_queries(client, collection, mode):
    """Opt in only inside the two probe scripts. Never change a benchmark exit code on I/O failure."""
    family = os.getenv("RAG_BENCHMARK_QUERY_TRACE")
    if family is None:
        yield
        return
    if (family not in MODES or os.getenv("GITHUB_ACTIONS") != "true"
            or os.getenv("RAG_LOAD_TEST_ISOLATED") != "1" or os.getenv("RAG_DISABLE_DOTENV") != "1"
            or os.getenv("QDRANT_API_KEY") or os.getenv("QDRANT_URL")
            or os.getenv("QDRANT_TEST_URL") != URL or client.http.client.host != URL):
        raise RuntimeError("Query tracing requires isolated credential-free CI")
    trace = QueryTrace(family, mode, collection, correlate_upserts=True)
    api = client.http.client
    previous = api.middleware
    api.add_middleware(trace)
    try:
        yield
    finally:
        api.middleware = previous
        try:
            with trace_path(family, mode).open("x", encoding="utf-8") as out:
                json.dump(trace.report, out, allow_nan=False)
        except OSError:
            print("Query trace write failed", file=sys.stderr)
