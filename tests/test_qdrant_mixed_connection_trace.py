"""Mixed transport telemetry over an in-memory HTTP/1.1 backend. No external service."""
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
import json
from types import SimpleNamespace

import httpcore
import httpx
import pytest
from qdrant_client.http.api_client import ApiClient
from qdrant_client.http.exceptions import ResponseHandlingException

from scripts import benchmark_mixed_read_write as benchmark
from scripts.qdrant_connection_trace import ConnectionTrace, MAX_MIXED_CONNECTIONS, mixed_case
from scripts.qdrant_query_trace import (
    COUNTS, JOURNAL_COUNTS, MAX_TRACE_BYTES, MODES, UPSERT_COUNTS, URL,
    QueryTrace, trace_path, trace_queries,
)
from scripts.qdrant_server_query_summary import read_traces, summarize
from tests.test_qdrant_query_trace import (
    NAME, isolated, journal_line, journal_request, line, observation, request, write_line, write_request,
)

RESPONSE = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}"


@contextmanager
def client(responses):
    transport = httpx.HTTPTransport()
    transport._pool._network_backend = httpcore.MockBackend(responses)
    api = ApiClient(URL, transport=transport)
    try:
        yield api, SimpleNamespace(http=SimpleNamespace(client=api))
    finally:
        api.close()


def enable(monkeypatch, tmp_path):
    isolated(monkeypatch)
    monkeypatch.setenv("RAG_BENCHMARK_CONNECTION_TRACE", "mixed")
    monkeypatch.chdir(tmp_path)
    trace_path("mixed", "guarded").parent.mkdir()


def test_eof_on_reused_query_records_the_task_gap_and_one_missing_id(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    with client([RESPONSE, b""]) as (api, owner):
        previous = api.middleware
        with pytest.raises(ResponseHandlingException):
            with trace_queries(owner, NAME, "guarded"):
                with mixed_case(1, "reader", 27):
                    assert api.middleware(request(), api.send_inner).status_code == 200
                with mixed_case(1, "reader", 26):
                    api.middleware(request(), api.send_inner)
        assert api.middleware is previous
    report, = read_traces("mixed")
    assert report["schema"] == 7 and report["connection_trace_available"]
    a, b = report["queries"]
    assert (a["id"], b["id"]) == (1, 2)
    assert b["error"] == "RemoteProtocolError" and not b["connect_started"]
    item = b["connection"]
    assert (item["cycle"], item["role"], item["index"]) == (1, "reader", 26)
    assert item["request_no"] == 2 and item["id"] == a["connection"]["id"]
    assert item["send_ns"] <= item["headers_start_ns"] <= item["headers_failed_ns"]
    assert item["pool_close"] is None and item["body_complete_ns"] is None
    result = summarize(BytesIO(line(NAME, 1)), traces=[report])
    assert result["schema"] == "qdrant-server-query-summary-v7"
    assert not result["client_correlation_verified"] and not result["production_approved"]
    group, = result["correlation"]
    assert group["client_only"] == group["client_failures"] == group["matched"] == 1
    failure, = group["examples"]
    assert failure["previous_query_id"] == 1 and failure["server"] is None
    assert failure["previous_body_to_send_ns"] == item["send_ns"] - a["connection"]["body_complete_ns"] >= 0
    assert failure["approx_header_end_minus_log_us"] is None
    assert "private" not in json.dumps(report) + json.dumps(result)


def test_ingest_and_journal_are_still_traced_and_intervening_write_breaks_query_link(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    with client([RESPONSE] * 6) as (api, owner):
        with trace_queries(owner, NAME, "guarded"):
            with mixed_case(0, "reader", 0):
                api.middleware(request(), api.send_inner)
            for req, op in [(journal_request("retrieve"), "retrieve"), (write_request(), "upsert"),
                            (journal_request("delete"), "delete")]:
                # The shared write fixture normally requests Connection: close.
                req.headers["Connection"] = "keep-alive"
                api.middleware(req, api.send_inner)
                assert req.headers["User-Agent"] == f"rag-{op}/1"
            with mixed_case(0, "delete_check", 0):
                api.middleware(request(), api.send_inner)
    report, = read_traces("mixed")
    logs = line(NAME, 1) + write_line(NAME, 1) + b"".join(
        journal_line(NAME, op, 1) for op in JOURNAL_COUNTS)
    group, = summarize(BytesIO(logs), traces=[report])["correlation"]
    for op in ("upsert", *JOURNAL_COUNTS):
        assert group[f"{op}_correlation"]["matched"] == 1
    example, = group["examples"]
    assert example["previous_query_id"] is example["previous_body_to_send_ns"] is None
    assert example["client"]["connection"]["id"] == report["queries"][0]["connection"]["id"]
    assert example["client"]["connection"]["request_no"] == 5
    assert example["client"]["connection"]["role"] == "delete_check"


def mixed_report(name=NAME, mode="guarded", count=2):
    trace = QueryTrace("mixed", mode, name, correlate_upserts=True, correlate_journal=True,
                       connections=ConnectionTrace(mixed=True))
    report = trace.report
    report.update(schema=7, connection_trace_available=True)
    for operation, n in {"upsert": UPSERT_COUNTS["mixed"], **JOURNAL_COUNTS}.items():
        report[operation + "s"].update(attempts=n, connect_started=n)
    for i in range(count):
        row = observation(i + 1)
        cycle, n = divmod(i, 84)
        role, index = ("reader", n) if n < 80 else (("upsert_check", n - 80) if n < 83 else ("delete_check", 0))
        stamp = i * 100_000
        with mixed_case(cycle, role, index):
            item = ConnectionTrace.observation(mixed=True)
        item.update(id=3000, request_no=i + 1200, send_ns=stamp,
                    headers_start_ns=stamp + 25_000, body_complete_ns=stamp + 80_000)
        row.update(connection=item, connect_started=False)
        report["queries"].append(row)
    return report


def test_complete_mixed_workload_requires_all_tasks_point_calls_and_body_events():
    reports, logs = [], []
    for n, mode in enumerate(MODES["mixed"]):
        name = "mixed_" + f"{n:032x}"
        report = mixed_report(name, mode, COUNTS["mixed"])
        assert len(json.dumps(report)) < MAX_TRACE_BYTES
        reports.append(report)
        logs.extend(line(name, i) for i in range(420, 0, -1))
        logs.extend(write_line(name, i) for i in range(1, 1579))
        for op, count in JOURNAL_COUNTS.items():
            logs.extend(journal_line(name, op, i) for i in range(1, count + 1))
    raw = b"".join(logs)

    def collect(data=raw):
        return summarize(BytesIO(data), traces=reports)

    assert collect()["client_correlation_verified"]
    assert not collect(raw.removesuffix(logs[-1]))["client_correlation_verified"]
    rows = reports[0]["queries"]
    first, other = rows[0]["connection"], rows[84]["connection"]
    first["cycle"], other["cycle"] = 1, 0
    assert not collect()["client_correlation_verified"]
    first["cycle"], other["cycle"] = 0, 1
    # Actual dispatch order may differ from reader submission order.
    first["index"], rows[1]["connection"]["index"] = 1, 0
    assert collect()["client_correlation_verified"]
    # The single writer checks each version in sequence before deleting it.
    rows[80]["connection"]["index"], rows[81]["connection"]["index"] = 1, 0
    assert not collect()["client_correlation_verified"]
    rows[80]["connection"]["index"], rows[81]["connection"]["index"] = 0, 1
    first["body_complete_ns"] = None
    assert not collect()["client_correlation_verified"]
    first["body_complete_ns"] = 80_000
    reports[0]["connection_trace_available"] = False
    assert not collect()["client_correlation_verified"]
    reports[0]["connection_trace_available"] = True
    rows[-1]["connection"]["pool_close"] = {"state": "ACTIVE", "start_ns": 41_920_000, "end_ns": 41_921_000}
    result = collect()
    assert not result["client_correlation_verified"]
    assert result["correlation"][0]["connections"]["active_pool_closes"] == 1


@pytest.mark.parametrize("change", [
    {"cycle": True}, {"cycle": 5}, {"cycle": -1}, {"role": "private"}, {"role": {}},
    {"index": True}, {"index": -1}, {"index": 80}, {"index": 0},
    {"role": "upsert_check", "index": 3}, {"role": "delete_check", "index": 1},
    {"headers_start_ns": True}, {"headers_start_ns": None}, {"headers_start_ns": 90_000},
    {"body_complete_ns": False}, {"body_complete_ns": 124_000}, {"body_complete_ns": 10**14},
    {"id": MAX_MIXED_CONNECTIONS + 1}, {"request_no": MAX_MIXED_CONNECTIONS + 1},
    {"extra": "private"},
])
def test_invalid_mixed_task_or_connection_cannot_be_exported(change):
    report = mixed_report()
    report["queries"][1]["connection"].update(change)
    with pytest.raises(ValueError, match="connection"):
        summarize(BytesIO(b""), traces=[report])


def test_unlabelled_tasks_and_reset_after_exception():
    with pytest.raises(RuntimeError):
        with mixed_case(1, "reader", 0):
            with mixed_case(1, "upsert_check", 1):
                assert ConnectionTrace.observation(mixed=True)["role"] == "upsert_check"
            assert ConnectionTrace.observation(mixed=True)["role"] == "reader"
            raise RuntimeError
    row = ConnectionTrace.observation(mixed=True)
    assert row["role"] is row["cycle"] is row["index"] is None
    report = mixed_report()
    report["queries"][1]["connection"].update(cycle=None, role=None, index=None)
    assert not summarize(BytesIO(b""), traces=[report])["correlation"][0]["connections"]["complete"]


def test_mixed_active_close_is_linked_only_to_the_exact_failed_request():
    trace = mixed_report()
    first, failed = trace["queries"]
    failed.update(error="ReadError", errno=9, status=None, stage_errors=[
        {"stage": "http11.send_request_headers", "error": "WriteError", "errno": 9},
        {"stage": "http11.receive_response_headers", "error": "ReadError", "errno": 9}])
    failed["connection"].update(body_complete_ns=None, headers_failed_ns=175_000,
                                pool_close={"state": "ACTIVE", "start_ns": 120_000, "end_ns": 180_000})
    group, = summarize(BytesIO(line(NAME, 2) + line(NAME, 1)), traces=[trace])["correlation"]
    assert group["connections"]["active_close_overlaps_header_error"] == 1
    assert not group["complete"] and group["matched"] == 2
    example, = group["examples"]
    assert example["previous_query_id"] == first["id"] and example["server"]["status"] == 200
    assert example["client"]["stage_errors"] == failed["stage_errors"]
    assert first["connection"]["pool_close"] is None


def test_unavailable_pool_preserves_job_failure_and_does_not_claim_coverage(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    monkeypatch.setattr(httpcore, "__version__", "untested")
    with client([RESPONSE]) as (api, owner):
        with pytest.raises(RuntimeError, match="original"):
            with trace_queries(owner, NAME, "guarded"):
                with mixed_case(0, "reader", 0):
                    assert api.middleware(request(), api.send_inner).status_code == 200
                raise RuntimeError("original")
    report, = read_traces("mixed")
    assert not report["connection_trace_available"]
    result = summarize(BytesIO(line(NAME, 1)), traces=[report])
    assert not result["correlation"][0]["connections"]["complete"]


def test_zero_idle_mixed_capture_fits_ingest_and_uses_its_own_identity_budget(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    monkeypatch.setattr("scripts.qdrant_connection_trace.MAX_CONNECTIONS", 1)
    monkeypatch.setattr("scripts.qdrant_connection_trace.MAX_MIXED_CONNECTIONS", 2)
    with client([RESPONSE]) as (api, owner):
        with trace_queries(owner, NAME, "guarded"):
            for i in range(3):
                with mixed_case(0, "reader", i):
                    req = request()
                    req.headers["Connection"] = "close"
                    assert api.middleware(req, api.send_inner).status_code == 200
    trace, = read_traces("mixed")
    assert not trace["connection_trace_available"]
    assert [row["connection"]["id"] for row in trace["queries"]] == [1, 2, None]
    assert not summarize(BytesIO(b""), traces=[trace])["client_correlation_verified"]


@pytest.mark.parametrize("logged, delta", [(False, None), (True, 4_997_000), (True, -75_000)])
def test_header_offsets_are_signed_and_unknown_without_a_server_id(logged, delta):
    report = mixed_report()
    row = report["queries"][1]
    stamp = int(datetime.fromisoformat("2026-12-17T00:00:01+00:00").timestamp()) * 1_000_000 + 123456
    row.update(status=None, error="ReadTimeout", elapsed_us=5_000_150, headers_wait_us=5_000_000,
               started_unix_us=stamp - 5_000_025 + (delta or 0),
               stage_errors=[{"stage": "http11.receive_response_headers", "error": "ReadTimeout", "errno": None}])
    row["connection"].update(headers_failed_ns=5_000_125_000, body_complete_ns=None)
    write = {k: v for k, v in row.items() if k != "connection"}
    report["upserts"].update(failures=1, examples=[dict(write, connect_started=True)], with_stage_errors=1)
    raw = line(NAME, 1) + (write_line(NAME, 2) + line(NAME, 2) if logged else b"")
    group, = summarize(BytesIO(raw), traces=[report])["correlation"]
    issue, = group["examples"]
    point, = group["upsert_correlation"]["examples"]
    assert issue["approx_header_end_minus_log_us"] == point["approx_header_end_minus_log_us"] == delta
    assert issue["previous_body_to_send_ns"] == 20_000
    assert not group["complete"]


def test_v7_rejects_overlapping_responses_mixed_versions_and_wrong_workload():
    report = mixed_report()
    report["queries"][0]["connection"]["body_complete_ns"] = 120_000
    with pytest.raises(ValueError, match="lifetime"):
        summarize(BytesIO(b""), traces=[report])
    with pytest.raises(ValueError, match="trace"):
        summarize(BytesIO(b""), family="retrieval", traces=[mixed_report()])
    old = QueryTrace("mixed", "optimized", "mixed_" + "b" * 32, correlate_upserts=True, correlate_journal=True)
    with pytest.raises(ValueError, match="trace"):
        summarize(BytesIO(b""), traces=[mixed_report(), old.report])
    with pytest.raises(ValueError, match="diagnostic"):
        QueryTrace("mixed", "guarded", NAME, correlate_upserts=True, connections=ConnectionTrace(mixed=True))


def test_actual_benchmark_worker_labels_survive_thread_pool_dispatch(monkeypatch, tmp_path):
    """Exercise the production benchmark loop against an in-memory service stand-in."""
    enable(monkeypatch, tmp_path)
    monkeypatch.setattr(benchmark, "require_ci", lambda: None)
    monkeypatch.setattr(benchmark, "instrument_writer", lambda r: SimpleNamespace(report=lambda: {}))
    for key in ("RAG_BM25_ENGINE", "RAG_ADAPTIVE_HYBRID", "RAG_LEXICAL_COVERAGE"):
        monkeypatch.setenv(key, "off")
    with client([RESPONSE] * 180) as (api, owner):
        owner.count = lambda *a, **kw: SimpleNamespace(count=10)
        owner.delete_collection = lambda name: True

        class Pipeline:
            def __init__(self, *, collection_name, **kwargs):
                self.name = collection_name
                self.vector_store = SimpleNamespace(store=SimpleNamespace(client=owner), close=lambda: None)
                self.num_chunks = 10
                self.index_recovery_required = False
                self._index_lock = None

            def add_texts(self, *args):
                pass

            def close_transaction_journal(self):
                pass

            def add_files(self, files, **kwargs):
                self.text = files["mutable.txt"].read_text(encoding="utf-8")

            def retrieve(self, query, k, filter):
                req = httpx.Request("POST", f"{URL}/collections/{self.name}/points/query")
                api.middleware(req, api.send_inner)
                if filter["source"] == "mixed/mutable.txt":
                    return [SimpleNamespace(page_content=self.text)] if self.text else []
                return [SimpleNamespace(metadata=filter)]

            def delete_documents(self, criterion):
                self.text = ""
                return 1

        monkeypatch.setattr(benchmark, "AdvancedRAG", Pipeline)
        result = benchmark.run(10, "guarded", cycles=2, readers_per_cycle=80, workers=8)
    trace, = read_traces("mixed")
    assert result["passed"] and result["reads"] == 160 and result["upserts"] == 6
    assert trace["schema"] == 7 and len(trace["queries"]) == 168
    for cycle in range(2):
        items = [q["connection"] for q in trace["queries"] if q["connection"]["cycle"] == cycle]
        assert sorted(x["index"] for x in items if x["role"] == "reader") == list(range(80))
        assert [x["index"] for x in items if x["role"] == "upsert_check"] == [0, 1, 2]
        assert [x["index"] for x in items if x["role"] == "delete_check"] == [0]
        assert all(x["body_complete_ns"] is not None for x in items)
