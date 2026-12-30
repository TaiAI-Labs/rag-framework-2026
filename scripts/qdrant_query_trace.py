"""Bounded HTTP observations for the two isolated synthetic Qdrant diagnostics."""
from contextlib import contextmanager, nullcontext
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
# The mixed workload captures 100k initial IDs in windows of 128. Each
# cycle captures three new versions and two obsolete IDs by ID, deletes
# the obsolete versions and finally deletes the current version by filter.
JOURNAL_COUNTS = {"retrieve": (100_000 + 127) // 128 + 5 * (3 + 2), "delete": 5 * (2 + 1)}
JOURNAL_SCHEMAS = (5, 7, 8)
CONNECTION_SCHEMAS = (6, 7, 8)
MODES = {"retrieval": ("legacy", "combined", "legacy_guarded", "combined_guarded"),
         "mixed": ("guarded", "optimized")}
PREFIXES = {"retrieval": "load_test_", "mixed": "mixed_"}
MAX_QUERIES = 512
MAX_POINT_CALLS = 2048  # Per endpoint, including interrupted rollbacks.
MAX_STAGE_ERRORS = 3
MAX_POINT_ERRORS = 8
MAX_UPSERTS = MAX_POINT_CALLS
MAX_UPSERT_ERRORS = MAX_POINT_ERRORS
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

    def __init__(self, family, mode, collection, *, correlate_upserts=False, correlate_journal=False,
                 connections=None):
        if (family not in MODES or mode not in MODES[family]
                or not re.fullmatch(PREFIXES[family] + r"[0-9a-f]{32}", collection)):
            raise ValueError("Invalid synthetic collection or mode")
        self._points = f"/collections/{collection}/points".encode("ascii")
        self._path = self._points + b"/query"
        self._lock = threading.Lock()
        if connections is not None and (not correlate_upserts or connections.mixed != (family == "mixed")
                                        or (connections.mixed and not correlate_journal)):
            raise ValueError("Connection tracing requires the matching retrieval or mixed diagnostic")
        self._connections = connections
        self.report = {"schema": 3, "mode": mode, "collection": collection,
                       "upserts": {"attempts": 0, "failures": 0, "examples": []},
                       "queries": [], "overflow": False}
        if correlate_upserts:
            self.report["schema"] = 4
            self.report["upserts"].update(connect_started=0, with_stage_errors=0)
        if correlate_journal:
            if family != "mixed" or not correlate_upserts:
                raise ValueError("Journal tracing requires the mixed upsert diagnostic")
            self.report["schema"] = 5
            for operation in JOURNAL_COUNTS:
                self.report[operation + "s"] = {"attempts": 0, "failures": 0, "examples": [],
                                                "connect_started": 0, "with_stage_errors": 0}

    def _send_point_call(self, request, send, operation):
        calls = self.report[operation + "s"]
        with self._lock:
            calls["attempts"] += 1
            number = calls["attempts"]
            if number > MAX_POINT_CALLS:
                self.report["overflow"] = True
        if number > MAX_POINT_CALLS:
            return send(request)
        if self.report["schema"] >= 4:
            row = self._observation(number)
            try:
                return self._send_observed(request, send, row, "rag-" + operation)
            finally:
                with self._lock:
                    calls["connect_started"] += int(row["connect_started"])
                    calls["with_stage_errors"] += int(bool(row["stage_errors"]))
                    if row["status"] != 200:
                        calls["failures"] += 1
                        if len(calls["examples"]) < MAX_POINT_ERRORS:
                            calls["examples"].append(row)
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
                    calls["failures"] += 1
                    if len(calls["examples"]) < MAX_POINT_ERRORS:
                        calls["examples"].append(problem)

    @staticmethod
    def _observation(number):
        return {"id": number, "connect_started": False, "stage_errors": [],
                "headers_start_us": None, "headers_wait_us": None,
                "error": None, "errno": None, "status": None}

    def __call__(self, request, send):
        if request.url.host != "127.0.0.1" or request.url.scheme != "http":
            return send(request)
        path = request.url.raw_path.partition(b"?")[0]
        if request.method == "PUT" and path == self._points:
            return self._send_point_call(request, send, "upsert")
        if self.report["schema"] in JOURNAL_SCHEMAS and request.method == "POST":
            if path == self._points:
                return self._send_point_call(request, send, "retrieve")
            if path == self._points + b"/delete":
                return self._send_point_call(request, send, "delete")
        if request.method != "POST" or request.url.raw_path != self._path:
            return send(request)
        with self._lock:
            rows = self.report["queries"]
            full = len(rows) >= MAX_QUERIES
            if full:
                self.report["overflow"] = True
            else:
                row = self._observation(len(rows) + 1)
                if self._connections is not None:
                    row["connection"] = self._connections.observation(mixed=self._connections.mixed)
                rows.append(row)
        if full:
            return send(request)
        return self._send_observed(request, send, row, "rag-probe")

    def _send_observed(self, request, send, row, prefix):
        on_connection = self._connections.bind(row, prefix) if self._connections else None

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
            if on_connection is not None:
                on_connection(event, info)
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
    connections = None
    option = os.getenv("RAG_BENCHMARK_CONNECTION_TRACE")
    if option in ("1", "mixed", "mixed_peer"):
        from scripts.qdrant_connection_trace import ConnectionTrace
        connections = ConnectionTrace(mixed=option != "1", observe_peer=option == "mixed_peer")
    trace = QueryTrace(family, mode, collection, correlate_upserts=True, correlate_journal=family == "mixed",
                       connections=connections)
    api = client.http.client
    previous = api.middleware
    try:
        with connections.watch(api, trace.report) if connections is not None else nullcontext():
            api.add_middleware(trace)
            yield connections
    finally:
        api.middleware = previous
        try:
            with trace_path(family, mode).open("x", encoding="utf-8") as out:
                json.dump(trace.report, out, allow_nan=False)
        except OSError:
            print("Query trace write failed", file=sys.stderr)
