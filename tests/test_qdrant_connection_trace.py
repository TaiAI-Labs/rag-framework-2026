"""HTTP/1.1 pool observations use a real httpcore pool over an in-memory stream."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from io import BytesIO
import json
import threading
from types import SimpleNamespace

import httpcore
import httpx
import pytest
from qdrant_client.http.api_client import ApiClient
from qdrant_client.http.exceptions import ResponseHandlingException

from scripts.benchmark_retrieval_load import run_level
from scripts.benchmark_retrieval_memory import cases
from scripts.qdrant_connection_trace import ConnectionTrace, MAX_CONNECTIONS, measured_case
from scripts.qdrant_query_trace import (
    MAX_TRACE_BYTES, MODES, QueryTrace, URL, trace_path, trace_queries,
)
from scripts.qdrant_server_query_summary import read_traces, summarize


NAME = "load_test_" + "a" * 32
MODE = "combined_guarded"
RESPONSE = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"


def query(api, name=NAME):
    request = api._client.build_request("POST", f"{URL}/collections/{name}/points/query",
                                        headers={"User-Agent": "private"}, content=b"private")
    return api.middleware(request, api.send_inner)


def access(name, number, *, method="POST"):
    endpoint, tag = ("/query", "probe") if method == "POST" else ("?wait=true", "upsert")
    return (f'2026-12-27T00:00:01.123456Z INFO actix_web::middleware::logger: 127.0.0.1 '
            f'"{method} /collections/{name}/points{endpoint} HTTP/1.1" 200 2 "-" '
            f'"rag-{tag}/{number}" 0.000123\n').encode()


@contextmanager
def observed(*, idle=20, backend=None):
    transport = httpx.HTTPTransport(limits=httpx.Limits(max_keepalive_connections=idle))
    pool = transport._pool
    pool._network_backend = backend or httpcore.MockBackend([RESPONSE] * 4)
    api = ApiClient(URL, transport=transport)
    watch = ConnectionTrace()
    trace = QueryTrace("retrieval", MODE, NAME, correlate_upserts=True, connections=watch)
    previous = pool._close_connections
    api.add_middleware(trace)
    try:
        with watch.watch(api, trace.report):
            yield api, trace.report, pool
    finally:
        assert pool._close_connections == previous
        api.close()


def summary(trace, log=b""):
    result = summarize(BytesIO(log), family="retrieval", traces=[trace])
    assert result["schema"] == "qdrant-server-query-summary-v6"
    assert not result["production_approved"] and not result["client_correlation_verified"]
    return result["correlation"][0]


def test_actual_reuse_preserves_the_connection_ordinal_across_untagged_calls():
    with observed() as (api, trace, _):
        assert query(api).status_code == 200
        api._client.get(URL + "/unrelated")
        with measured_case(20, "broad"):
            assert query(api).status_code == 200
    first, second = trace["queries"]
    assert trace["connection_trace_available"] and "private" not in json.dumps(trace)
    a, b = first["connection"], second["connection"]
    assert a["id"] == b["id"] and (a["request_no"], b["request_no"]) == (1, 3)
    assert first["connect_started"] and not second["connect_started"]
    assert (a["workers"], a["route"]) == (0, None)
    assert (b["workers"], b["route"]) == (20, "broad")
    assert a["send_ns"] <= b["send_ns"] and a["pool_close"] is b["pool_close"] is None
    stats = summary(trace, access(NAME, 2) + access(NAME, 1))["connections"]
    assert stats["accepted"] == 2 and stats["reused"] == stats["connections"] == 1


def test_pool_eviction_at_zero_idle_is_distinct_from_active_close():
    with observed(idle=0) as (api, trace, _):
        for _ in range(3):
            assert query(api).status_code == 200
    items = [q["connection"] for q in trace["queries"]]
    assert len({item["id"] for item in items}) == 3
    for item in items:
        close = item["pool_close"]
        assert item["request_no"] == 1 and close["state"] == "IDLE"
        assert item["send_ns"] <= close["start_ns"] <= close["end_ns"]
    stats = summary(trace)["connections"]
    assert stats["pool_closes"] == 3 and not stats["active_pool_closes"]


@pytest.mark.parametrize("logged", [False, True])
def test_active_close_paired_with_the_exact_failed_send_and_server_id(logged):
    waiting, resume = threading.Event(), threading.Event()

    class BlockSecondRead(httpcore.MockStream):
        def read(self, *args, **kwargs):
            if not self._buffer:
                waiting.set()
                assert resume.wait(timeout=10)
            return super().read(*args, **kwargs)

    class Backend(httpcore.MockBackend):
        def connect_tcp(self, *args, **kwargs):
            return BlockSecondRead([RESPONSE])

    with observed(backend=Backend([])) as (api, trace, pool):
        assert query(api).status_code == 200
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(query, api)
            try:
                assert waiting.wait(timeout=10)
                pool.close()  # An explicit, controlled close, only in this mock test.
            finally:
                resume.set()
            with pytest.raises(ResponseHandlingException):
                future.result(timeout=10)
    first, second = trace["queries"]
    a, b = first["connection"], second["connection"]
    assert a["id"] == b["id"] and a["pool_close"] is None
    assert b["request_no"] == 2 and b["pool_close"]["state"] == "ACTIVE"
    assert b["send_ns"] <= b["pool_close"]["start_ns"] <= b["pool_close"]["end_ns"] < b["headers_failed_ns"]
    assert second["error"] == "ReadError" and len(trace["queries"]) == 2
    result = summary(trace, access(NAME, 1) + (access(NAME, 2) if logged else b""))
    stats = result["connections"]
    assert stats["active_pool_closes"] == stats["active_close_before_header_error"] == 1
    example, = result["examples"]
    assert example["client"] == second
    assert example["previous_query_id"] == first["id"]
    assert (example["server"] is not None) == logged
    assert not result["complete"]


def test_local_error_cleanup_does_not_count_as_a_pool_close():
    with observed(backend=httpcore.MockBackend([])) as (api, trace, _):
        with pytest.raises(ResponseHandlingException):
            query(api)
    row, = trace["queries"]
    assert row["error"] == "RemoteProtocolError"
    assert row["connection"]["headers_failed_ns"] is not None
    assert row["connection"]["pool_close"] is None
    assert summary(trace)["connections"]["pool_closes"] == 0


def test_run_level_tags_the_actual_case_and_leaves_no_context(monkeypatch):
    monkeypatch.setenv("RAG_BENCHMARK_CONNECTION_TRACE", "1")
    work = [(text, f"doc-{n}", group) for text, n, group in cases(10_000)]
    with observed(idle=0) as (api, trace, _):
        def search(text, k, filter):
            assert query(api).status_code == 200
            return [SimpleNamespace(metadata={"source": "doc-0", **filter})]

        data = run_level(SimpleNamespace(hybrid_search=search), work, 20)
        assert data["queries"] == 80
        assert query(api).status_code == 200
    items = [q["connection"] for q in trace["queries"]]
    assert all(item["workers"] == 20 for item in items[:-1])
    for route in ("short", "lexical", "balanced", "broad"):
        assert sum(item["route"] == route for item in items) == 20
    assert items[-1]["workers"] == 0 and items[-1]["route"] is None
    assert summary(trace)["connections"]["accepted"] == 81


def test_explicit_opt_in_restores_middleware_and_handles_unsupported_transport(monkeypatch, tmp_path):
    for key, value in {"GITHUB_ACTIONS": "true", "RAG_LOAD_TEST_ISOLATED": "1", "QDRANT_TEST_URL": URL,
                       "RAG_BENCHMARK_QUERY_TRACE": "retrieval", "RAG_BENCHMARK_CONNECTION_TRACE": "1"}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.chdir(tmp_path)
    path = trace_path("retrieval", MODE)
    path.parent.mkdir()
    api = ApiClient(URL, transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    previous = api.middleware
    owner = SimpleNamespace(http=SimpleNamespace(client=api))
    try:
        with pytest.raises(RuntimeError, match="original"):
            with trace_queries(owner, NAME, MODE):
                assert query(api).status_code == 200
                raise RuntimeError("original")
        assert api.middleware is previous
        trace, = read_traces("retrieval")
        assert trace["schema"] == 6 and not trace["connection_trace_available"]
        assert not summary(trace)["connections"]["complete"]
        assert "private" not in path.read_text()
        monkeypatch.setenv("RAG_BENCHMARK_QUERY_TRACE", "mixed")
        with pytest.raises(ValueError, match="retrieval"):
            with trace_queries(owner, "mixed_" + "a" * 32, "guarded"):
                pytest.fail("must reject mixed workload")
    finally:
        api.close()


def fixture(name=NAME, mode=MODE, count=2):
    report = QueryTrace("retrieval", mode, name, correlate_upserts=True).report
    report.update(schema=6, connection_trace_available=True)
    report["upserts"].update(attempts=157, connect_started=157)
    for n in range(count):
        level = (0, 0, 1, 5, 10, 20)[n // 80]
        route = ("short", "lexical", "balanced", "broad")[n % 4] if level else None
        row = QueryTrace._observation(n + 1)
        row.update(status=200, started_unix_us=1_800_000_000_000_000 + n * 100, elapsed_us=80,
                   headers_start_us=10, headers_wait_us=45, connect_started=n == 0,
                   connection={"workers": level, "route": route, "id": 1, "request_no": n + 1,
                               "send_ns": 100_000 * n, "headers_failed_ns": None, "pool_close": None})
        report["queries"].append(row)
    return report


def test_full_coverage_required_and_active_close_blocks_even_successful_http_results():
    reports, logs = [], []
    for i, mode in enumerate(MODES["retrieval"]):
        name = f"load_test_{i:032x}"
        report = fixture(name, mode, count=480)
        assert len(json.dumps(report)) < MAX_TRACE_BYTES
        reports.append(report)
        logs.extend(access(name, n) for n in range(480, 0, -1))
        logs.extend(access(name, n, method="PUT") for n in range(1, 158))
    raw = b"".join(logs)

    def collect():
        return summarize(BytesIO(raw), family="retrieval", traces=reports)

    good = collect()
    assert good["client_correlation_verified"]
    assert all(r["connections"]["reused"] == 479 for r in good["correlation"])
    report["connection_trace_available"] = False
    assert not collect()["client_correlation_verified"]
    report["connection_trace_available"] = True
    early, late = (report["queries"][n]["connection"] for n in (160, 400))
    early["workers"], late["workers"] = late["workers"], early["workers"]
    assert not collect()["client_correlation_verified"]
    early["workers"], late["workers"] = late["workers"], early["workers"]
    item = report["queries"][-1]["connection"]
    item["route"] = "short"
    assert not collect()["client_correlation_verified"]
    item["route"] = "broad"
    item["pool_close"] = {"state": "ACTIVE", "start_ns": 48_000_000, "end_ns": 48_000_001}
    result = collect()
    assert not result["client_correlation_verified"]
    group = result["correlation"][-1]
    assert not group["client_failures"] and group["connections"]["active_pool_closes"] == 1
    example, = group["examples"]
    assert example["client"]["id"] == 480 and example["server"]["status"] == 200


@pytest.mark.parametrize("failed,order", [
    (110_000, "after"), (120_000, "overlaps"), (121_000, "overlaps"),
    (122_000, "overlaps"), (123_000, "before"),
])
def test_close_bracket_respects_overlaps_and_does_not_infer_a_missing_predecessor(failed, order):
    trace = fixture()
    row = trace["queries"][1]
    row.update(status=None, error="ReadError", errno=9,
               stage_errors=[{"stage": "http11.receive_response_headers", "error": "ReadError", "errno": 9}])
    row["connection"].update(request_no=3, headers_failed_ns=failed,
                             pool_close={"start_ns": 120_000, "end_ns": 122_000, "state": "ACTIVE"})
    result = summary(trace, access(NAME, 2) + access(NAME, 1))
    example, = result["examples"]
    assert example["previous_query_id"] is None
    for label in ("before", "overlaps", "after"):
        assert result["connections"][f"active_close_{label}_header_error"] == int(label == order)


def test_order_by_connection_ordinal_when_query_ids_are_out_of_order():
    trace = fixture()
    first, second = trace["queries"]
    first["connection"], second["connection"] = second["connection"], first["connection"]
    first["connect_started"], second["connect_started"] = False, True
    result = summary(trace, access(NAME, 2))
    example, = result["examples"]
    assert example["client"]["id"] == 1 and example["previous_query_id"] == 2
    assert example["server"] is None


def test_connection_limit_cannot_suppress_requests_or_reuse_an_id(monkeypatch):
    monkeypatch.setattr("scripts.qdrant_connection_trace.MAX_CONNECTIONS", 1)
    with observed(idle=0) as (api, trace, _):
        assert [query(api).status_code for _ in range(3)] == [200] * 3
    assert [q["connection"]["id"] for q in trace["queries"]] == [1, None, None]
    assert not trace["connection_trace_available"]
    assert not summary(trace)["connections"]["complete"]


@pytest.mark.parametrize("change", [
    {"route": "private"}, {"workers": True}, {"workers": 999}, {"extra": "private"},
    {"request_no": 1}, {"request_no": False}, {"request_no": -1}, {"request_no": None},
    {"id": True}, {"id": MAX_CONNECTIONS + 1}, {"send_ns": -1}, {"headers_failed_ns": 10},
    {"pool_close": {"start_ns": 0, "end_ns": 1, "state": "private"}},
    {"pool_close": {"start_ns": 2, "end_ns": 1, "state": "IDLE"}},
    {"pool_close": {"start_ns": True, "end_ns": 1, "state": "ACTIVE"}},
    {"pool_close": {"start_ns": 1, "end_ns": 2, "state": "IDLE"}},
    {"pool_close": {"start_ns": 0, "end_ns": 1, "state": "IDLE", "extra": "private"}},
])
def test_reject_malformed_connection_observations_before_export(change):
    report = fixture()
    report["queries"][1]["connection"].update(change)
    with pytest.raises(ValueError, match="connection"):
        summary(report)


def test_reject_closed_id_reuse_and_mixed_or_ambiguous_versions():
    trace = fixture()
    trace["queries"][0]["connection"]["pool_close"] = {"start_ns": 1, "end_ns": 2, "state": "IDLE"}
    with pytest.raises(ValueError, match="lifetime"):
        summary(trace)
    with pytest.raises(ValueError):
        summarize(BytesIO(b""), family="mixed", traces=[dict(fixture(), mode="guarded", collection="mixed_" + "0"*32)])
    old = QueryTrace("retrieval", "legacy", "load_test_" + "b"*32, correlate_upserts=True)
    with pytest.raises(ValueError, match="trace"):
        summarize(BytesIO(b""), family="retrieval", traces=[fixture(), old.report])


def test_missing_assignment_and_failed_connect_are_incomplete():
    trace = fixture(count=1)
    row, = trace["queries"]
    row.update(connection=ConnectionTrace.observation(), status=None, error="ConnectTimeout",
               headers_start_us=None, headers_wait_us=None,
               stage_errors=[{"stage": "connection.connect_tcp", "error": "ConnectTimeout", "errno": None}])
    result = summary(trace)
    assert result["client_only"] == result["client_failures"] == 1
    assert result["connections"]["accepted"] == 0 and not result["complete"]


def test_unknown_httpcore_keeps_original_calls_and_unverified_evidence(monkeypatch):
    monkeypatch.setattr(httpcore, "__version__", "untested")
    with observed(idle=0) as (api, trace, pool):
        assert "_close_connections" not in vars(pool)
        assert query(api).status_code == 200
    row, = trace["queries"]
    assert row["status"] == 200 and row["connection"]["id"] is None
    assert not trace["connection_trace_available"]
    assert not summary(trace, access(NAME, 1))["connections"]["available"]


def test_observer_restores_methods_on_pool_close_error(monkeypatch):
    with observed() as (api, trace, pool):
        assert query(api).status_code == 200
        outer, = pool.connections
        failure = OSError("private")

        def broken():
            raise failure

        with monkeypatch.context() as patch:
            patch.setattr(outer, "close", broken)
            with pytest.raises(OSError) as caught:
                pool._close_connections([outer])
            assert caught.value is failure and outer.close is broken
    assert "private" not in json.dumps(trace) and not trace["connection_trace_available"]
