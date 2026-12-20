"""Synthetic, opt-in client/server query matching. Never require a live endpoint."""
from concurrent.futures import ThreadPoolExecutor
import errno
from io import BytesIO
import json
import sys
import threading
from types import SimpleNamespace

import httpx
import pytest
from qdrant_client.http.api_client import ApiClient
from qdrant_client.http.exceptions import ResponseHandlingException

from scripts.qdrant_query_trace import (
    COUNTS, MAX_QUERIES, MAX_STAGE_ERRORS, MAX_TRACE_BYTES, MAX_UPSERT_ERRORS, MODES, PREFIXES, URL,
    MAX_UPSERTS, UPSERT_COUNTS, QueryTrace, trace_path, trace_queries,
)
from scripts.qdrant_server_query_summary import main, read_traces, summarize


NAME = "mixed_" + "a" * 32
PATH = f"/collections/{NAME}/points/query"


def request():
    return httpx.Request("POST", URL + PATH, headers={"User-Agent": "not-for-output"},
                         content=b"private-payload")


def observation(number):
    return {"id": number, "connect_started": True, "stage_errors": [], "status": 200,
            "started_unix_us": 1_800_000_000_000_000, "headers_start_us": 25, "headers_wait_us": 50,
            "error": None, "errno": None, "elapsed_us": 87}


def line(name, number, *, status=200, seconds="0.001"):
    return (f'2026-12-17T00:00:01.123456Z INFO actix_web::middleware::logger: 127.0.0.1 '
            f'"POST /collections/{name}/points/query HTTP/1.1" {status} 385 "-" '
            f'"rag-probe/{number}" {seconds}\n').encode()


def test_middleware_tracks_simultaneous_requests_without_reordering_or_leaking_content():
    probe = QueryTrace("mixed", "guarded", NAME)
    barrier = threading.Barrier(8)
    sent = []
    response = httpx.Response(200)

    def send(req):
        assert req.content == b"private-payload"
        assert req.extensions["timeout"] == {"read": 5}
        sent.append(req.headers["User-Agent"])
        req.extensions["trace"]("connection.connect_tcp.started", {"token": "private"})
        barrier.wait(timeout=10)
        return response

    def query(_):
        req = request()
        req.extensions["timeout"] = {"read": 5}
        return probe(req, send)

    with ThreadPoolExecutor(max_workers=8) as executor:
        assert list(executor.map(query, range(8))) == [response] * 8
    assert sorted(sent) == [f"rag-probe/{n}" for n in range(1, 9)]
    assert [row["id"] for row in probe.report["queries"]] == list(range(1, 9))
    assert all(row["connect_started"] and row["status"] == 200 for row in probe.report["queries"])
    assert "private" not in json.dumps(probe.report)
    assert "not-for-output" not in json.dumps(probe.report)


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ReadError])
def test_single_failed_send_preserves_error_even_when_server_returned_success(error):
    probe = QueryTrace("mixed", "guarded", NAME)
    calls = []
    cause = error("private")
    cause.__cause__ = OSError(errno.EBADF, "private")
    failure = ResponseHandlingException(cause)

    def send(req):
        calls.append(1)
        req.extensions["trace"]("http11.receive_response_headers.started", {})
        req.extensions["trace"]("http11.receive_response_headers.failed", {"exception": cause})
        req.extensions["trace"]("http11.response_closed.failed", {})
        raise failure from cause

    with pytest.raises(ResponseHandlingException) as caught:
        probe(request(), send)
    assert calls == [1] and caught.value is failure
    summary = summarize(BytesIO(line(NAME, 1, seconds="6.5")), traces=[probe.report])
    group, = summary["correlation"]
    example, = group["examples"]
    assert group["matched"] == group["client_failures"] == 1
    assert example["client"]["error"] == error.__name__
    assert example["client"]["errno"] == errno.EBADF
    assert example["client"]["stage_errors"][0] == {
        "stage": "http11.receive_response_headers", "error": error.__name__, "errno": errno.EBADF}
    assert 0 <= example["client"]["headers_wait_us"] <= example["client"]["elapsed_us"]
    assert example["server"] == {"seconds": 6.5, "status": 200, "logged_utc": "2026-12-17T00:00:01.123456Z"}
    assert not summary["client_correlation_verified"] and not summary["production_approved"]
    assert "private" not in json.dumps(summary)


@pytest.mark.parametrize("url", [URL + PATH + "/other", URL + "/collections",
                                  URL + PATH + "?timeout=5", "https://other.invalid" + PATH])
def test_unrelated_requests_untouched(url):
    probe = QueryTrace("mixed", "optimized", NAME)
    req = httpx.Request("POST", url)
    assert probe(req, lambda r: r) is req
    assert "trace" not in req.extensions and "User-Agent" not in req.headers
    assert not probe.report["queries"]


def test_overflow_is_bounded_and_still_sends_each_request():
    probe = QueryTrace("mixed", "guarded", NAME)
    sent = []
    for _ in range(MAX_QUERIES + 1):
        probe(request(), lambda r: sent.append(r) or httpx.Response(200))
    assert len(sent) == MAX_QUERIES + 1 and sent[-1].headers["User-Agent"] == "not-for-output"
    assert "trace" not in sent[-1].extensions
    assert probe.report["overflow"] and len(probe.report["queries"]) == MAX_QUERIES


def isolated(monkeypatch):
    for key in ("GITHUB_ACTIONS", "RAG_LOAD_TEST_ISOLATED", "RAG_DISABLE_DOTENV",
                "QDRANT_TEST_URL", "RAG_BENCHMARK_QUERY_TRACE"):
        monkeypatch.setenv(key, {"GITHUB_ACTIONS": "true", "QDRANT_TEST_URL": URL,
                                "RAG_BENCHMARK_QUERY_TRACE": "mixed"}.get(key, "1"))
    monkeypatch.delenv("QDRANT_URL", raising=False)
    monkeypatch.delenv("QDRANT_API_KEY", raising=False)


@pytest.mark.parametrize("key,value", [
    ("GITHUB_ACTIONS", "false"), ("RAG_LOAD_TEST_ISOLATED", "0"), ("RAG_DISABLE_DOTENV", "0"),
    ("QDRANT_API_KEY", "private"), ("QDRANT_URL", URL), ("QDRANT_TEST_URL", "http://other.invalid"),
    ("RAG_BENCHMARK_QUERY_TRACE", "../outside"),
])
def test_not_enabled_outside_isolated_diagnostic(monkeypatch, key, value):
    isolated(monkeypatch)
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        with trace_queries(None, NAME, "guarded"):
            pytest.fail("must reject before accessing any client")


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("RAG_BENCHMARK_QUERY_TRACE", raising=False)
    with trace_queries(None, "arbitrary", "unknown"):
        pass


def test_ingest_failure_before_first_query_survives_an_empty_server_log():
    probe = QueryTrace("mixed", "guarded", NAME)
    req = httpx.Request("PUT", URL + f"/collections/{NAME}/points?wait=true",
                        headers={"User-Agent": "private"}, content=b"private")
    original = httpx.ReadTimeout("private")
    sent = []

    def upsert(request):
        sent.append(request)
        if len(sent) == 2:
            raise original
        return httpx.Response(200)

    assert probe(req, upsert).status_code == 200
    with pytest.raises(httpx.ReadTimeout) as error:
        probe(req, upsert)
    assert error.value is original and sent == [req, req]
    assert req.headers["User-Agent"] == "private" and "trace" not in req.extensions
    result = summarize(BytesIO(b""), traces=[probe.report])
    item, = result["correlation"]
    assert not result["groups"] and not result["client_correlation_verified"]
    assert item["matched"] == item["client_queries"] == item["server_queries"] == 0
    assert not item["complete"]
    stats = item["client_upserts"]
    assert stats["attempts"] == 2 and stats["failures"] == 1
    failed, = stats["examples"]
    assert failed["id"] == 2 and failed["error"] == "ReadTimeout"
    assert failed["elapsed_us"] >= 0 and failed["status"] is None
    assert "private" not in json.dumps(result)
    with pytest.raises(ValueError):
        summarize(BytesIO(b""), traces=iter([]))


def test_upsert_examples_are_bounded_and_validated_before_reporting():
    probe = QueryTrace("mixed", "guarded", NAME)
    req = httpx.Request("PUT", URL + f"/collections/{NAME}/points")
    for _ in range(MAX_UPSERT_ERRORS + 1):
        assert probe(req, lambda r: httpx.Response(503)).status_code == 503
    for path in (f"/collections/{NAME}/points/delete", "/collections/other/points"):
        probe(httpx.Request("PUT", URL + path), lambda r: httpx.Response(503))
    result = summarize(BytesIO(b""), traces=[probe.report])
    stats = result["correlation"][0]["client_upserts"]
    assert stats["attempts"] == stats["failures"] == MAX_UPSERT_ERRORS + 1
    assert len(stats["examples"]) == MAX_UPSERT_ERRORS
    assert all(e["status"] == 503 for e in stats["examples"])
    for row in ({"error": "private"}, {"status": 200}, {"id": 1}, {"elapsed_us": -1}, {"extra": "private"}):
        broken = dict(stats, examples=[*stats["examples"][:-1], dict(stats["examples"][-1], **row)])
        with pytest.raises(ValueError, match="client"):
            summarize(BytesIO(b""), traces=[dict(probe.report, upserts=broken)])
    for change in ({"attempts": 0}, {"failures": -1}, {"attempts": True}, {"examples": []}):
        with pytest.raises(ValueError, match="client"):
            summarize(BytesIO(b""), traces=[dict(probe.report, upserts=dict(stats, **change))])


def test_middleware_scope_and_error_preservation(monkeypatch, tmp_path):
    isolated(monkeypatch)
    monkeypatch.chdir(tmp_path)
    api = ApiClient(URL, transport=httpx.MockTransport(lambda req: httpx.Response(200)))
    owner = SimpleNamespace(http=SimpleNamespace(client=api))
    output = trace_path("mixed", "guarded")
    output.parent.mkdir()
    original = api.middleware
    try:
        for collection, mode in [(NAME, "../outside"), ("customer", "guarded")]:
            with pytest.raises(ValueError):
                with trace_queries(owner, collection, mode):
                    pytest.fail("invalid synthetic input")
        with pytest.raises(RuntimeError, match="primary"):
            with trace_queries(owner, NAME, "guarded"):
                assert api.middleware(request(), api.send_inner).status_code == 200
                raise RuntimeError("primary")
        assert api.middleware is original
        trace, = read_traces("mixed")
        assert trace["mode"] == "guarded" and len(trace["queries"]) == 1
        assert "private" not in output.read_text()
        # An existing output fails exclusive creation. Retain the first trace and primary failure.
        with pytest.raises(RuntimeError, match="second"):
            with trace_queries(owner, NAME, "guarded"):
                raise RuntimeError("second")
        assert list(read_traces("mixed")) == [trace]
        api.host = "https://other.invalid"
        with pytest.raises(RuntimeError):
            with trace_queries(owner, NAME, "guarded"):
                pytest.fail("wrong service")
    finally:
        api.close()


@pytest.mark.parametrize("family", ["mixed", "retrieval"])
def test_all_expected_modes_and_ids_required_in_any_order(family):
    traces, logs = [], []
    count = COUNTS[family]
    for i, mode in enumerate(MODES[family]):
        name = PREFIXES[family] + f"{i:032x}"
        report = QueryTrace(family, mode, name).report
        report["queries"] = [observation(n) for n in range(1, count + 1)]
        traces.append(report)
        logs.extend(line(name, n) for n in range(count, 0, -1))
    data = b"".join(logs)
    result = summarize(BytesIO(data), family=family, traces=traces)
    assert result["client_correlation_verified"] and not result["production_approved"]
    assert all(r["matched"] == count and not r["examples"] for r in result["correlation"])
    assert not summarize(BytesIO(data), family=family)["client_correlation_verified"]
    assert not summarize(BytesIO(data), family=family, traces=traces[:-1])["client_correlation_verified"]
    traces[0]["overflow"] = True
    assert not summarize(BytesIO(data), family=family, traces=traces)["client_correlation_verified"]


@pytest.mark.parametrize("family", ["mixed", "retrieval"])
def test_cli_reads_actual_middleware_output_and_keeps_partial_runs_incomplete(
    monkeypatch, tmp_path, capsys, family,
):
    isolated(monkeypatch)
    monkeypatch.setenv("RAG_BENCHMARK_QUERY_TRACE", family)
    monkeypatch.chdir(tmp_path)
    collection = PREFIXES[family] + "b" * 32
    mode = MODES[family][0]
    output = trace_path(family, mode)
    output.parent.mkdir()
    logged = []

    def serve(req):
        assert req.headers["User-Agent"] == "rag-probe/1"
        logged.append(line(collection, 1))
        return httpx.Response(200)

    api = ApiClient(URL, transport=httpx.MockTransport(serve))
    owner = SimpleNamespace(http=SimpleNamespace(client=api))
    try:
        with trace_queries(owner, collection, mode):
            req = httpx.Request("POST", f"{URL}/collections/{collection}/points/query")
            assert api.middleware(req, api.send_inner).status_code == 200
    finally:
        api.close()
    monkeypatch.setattr(sys, "argv", ["summary", "--family", family, "--correlate"])
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=BytesIO(b"".join(logged))))
    assert main() == 0
    summary = json.loads(capsys.readouterr().out)
    group, = summary["correlation"]
    assert group["matched"] == group["client_queries"] == group["server_queries"] == 1
    assert summary["schema"] == ("qdrant-server-query-summary-v5" if family == "mixed"
                                 else "qdrant-server-query-summary-v4")
    assert not summary["client_correlation_verified"]
    assert summary["missing_modes"] == sorted(MODES[family][1:])
    output.write_text('{"mode":"private"}', encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=BytesIO(b"".join(logged))))
    assert main() == 2
    captured = capsys.readouterr()
    assert not captured.out and "private" not in captured.err


def test_equal_counts_do_not_hide_missing_ids_conflicts_or_untagged_responses():
    report = QueryTrace("mixed", "guarded", NAME).report
    report["queries"] = [observation(1), observation(2), observation(3)]
    data = line(NAME, 2, status=503) + line(NAME, 4) + line(NAME, 1).replace(b"rag-probe/1", b"private")
    result = summarize(BytesIO(data), traces=[report])
    group, = result["correlation"]
    assert group["matched"] == group["status_conflicts"] == 1
    assert group["server_only"] == group["client_only"] == 2
    assert group["examples"][0]["server"] is None
    assert not group["complete"] and "private" not in json.dumps(result)


@pytest.mark.parametrize("bad", [{"id": True}, {"id": 2}, {"elapsed_us": -1}, {"error": "private"},
                                 {"headers_start_us": None}, {"headers_wait_us": 100},
                                 {"started_unix_us": True}, {"headers_wait_us": -1},
                                 {"stage_errors": [{"stage": "private", "error": "Other", "errno": None}]},
                                 {"stage_errors": "private"}, {"extra": "private"}, {"status": False}])
def test_malformed_rows_must_not_be_republished(bad):
    report = QueryTrace("mixed", "guarded", NAME).report
    report["queries"] = [dict(observation(1), **bad)]
    with pytest.raises(ValueError, match="client"):
        summarize(BytesIO(line(NAME, 1)), traces=[report])


def test_no_ambiguous_matches_or_unbounded_output(monkeypatch, tmp_path):
    trace = QueryTrace("mixed", "guarded", NAME).report
    trace["queries"] = [observation(n) for n in range(1, 65)]
    raw = line(NAME, 70)
    result = summarize(BytesIO(raw), traces=[trace])
    assert len(result["correlation"][0]["examples"]) == 32
    with pytest.raises(ValueError, match="Duplicate"):
        summarize(BytesIO(raw + raw), traces=[trace])
    with pytest.raises(ValueError, match="duplicate"):
        summarize(BytesIO(raw), traces=[trace, trace])
    monkeypatch.chdir(tmp_path)
    path = trace_path("mixed", "guarded")
    path.parent.mkdir()
    path.write_bytes(b"x" * (MAX_TRACE_BYTES + 1))
    with pytest.raises(ValueError, match="Oversized"):
        list(read_traces("mixed"))
    path.write_text('{"mode":"guarded","mode":"guarded"}', encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate field"):
        list(read_traces("mixed"))


def test_write_then_read_failure_keeps_both_events_in_order():
    probe = QueryTrace("mixed", "guarded", NAME)
    write = httpx.WriteError("private")
    write.__cause__ = OSError(errno.EPIPE, "private")
    read = httpx.ReadError("private")
    read.__cause__ = OSError(errno.EBADF, "private")

    def send(req):
        trace = req.extensions["trace"]
        trace("http11.send_request_headers.failed", {"exception": write})
        trace("http11.receive_response_headers.failed", {"exception": read})
        raise read

    with pytest.raises(httpx.ReadError):
        probe(request(), send)
    group, = summarize(BytesIO(line(NAME, 2)), traces=[probe.report])["correlation"]
    assert group["queries_with_stage_errors"] == group["client_only"] == 1
    entry, = group["examples"]
    assert entry["server"] is None
    assert entry["client"]["stage_errors"] == [
        {"stage": "http11.send_request_headers", "error": "WriteError", "errno": errno.EPIPE},
        {"stage": "http11.receive_response_headers", "error": "ReadError", "errno": errno.EBADF},
    ]
    assert not entry["client"]["connect_started"]
    assert "private" not in json.dumps(entry)


def test_suppressed_stage_errors_are_bounded_and_visible_after_http_success():
    probe = QueryTrace("mixed", "guarded", NAME)

    def send(req):
        for _ in range(MAX_STAGE_ERRORS + 1):
            req.extensions["trace"]("http11.send_request_body.failed", {"exception": httpx.WriteError("private")})
        return httpx.Response(200)

    assert probe(request(), send).status_code == 200
    result = summarize(BytesIO(line(NAME, 1)), traces=[probe.report])
    group, = result["correlation"]
    assert group["client_failures"] == 0 and group["queries_with_stage_errors"] == 1
    assert group["overflow"] and not group["complete"]
    assert len(group["examples"][0]["client"]["stage_errors"]) == MAX_STAGE_ERRORS


def write_line(name, number, **kwargs):
    return (line(name, number, **kwargs).replace(b"POST ", b"PUT ")
            .replace(b"/points/query ", b"/points?wait=true ")
            .replace(b"rag-probe/", b"rag-upsert/"))


def write_request():
    return httpx.Request("PUT", f"{URL}/collections/{NAME}/points?wait=true",
                         headers={"User-Agent": "private", "Connection": "close"}, content=b"private")


@pytest.mark.parametrize("logged", [False, True])
def test_ingest_timeout_keeps_the_exact_server_response_when_available(logged):
    probe = QueryTrace("mixed", "guarded", NAME, correlate_upserts=True)
    timeout = httpx.ReadTimeout("private")
    sent = []

    def send(req):
        sent.append(req.headers["User-Agent"])
        assert req.content == b"private" and req.headers["connection"] == "close"
        trace = req.extensions["trace"]
        trace("connection.connect_tcp.started", {})
        if len(sent) == 2:
            trace("http11.receive_response_headers.started", {})
            trace("http11.receive_response_headers.failed", {"exception": timeout})
            raise timeout
        return httpx.Response(200)

    probe(write_request(), send)
    with pytest.raises(httpx.ReadTimeout) as caught:
        probe(write_request(), send)
    assert caught.value is timeout and sent == ["rag-upsert/1", "rag-upsert/2"]
    data = (write_line(NAME, 2, seconds="5.2") if logged else b"") + write_line(NAME, 1)
    result = summarize(BytesIO(data), traces=[probe.report])
    assert result["schema"] == "qdrant-server-query-summary-v4"
    assert not result["groups"] and not result["client_correlation_verified"]
    group, = result["correlation"]
    assert not group["complete"] and group["client_upserts"]["connect_started"] == 2
    writes = group["upsert_correlation"]
    assert writes["matched"] == writes["server_upserts"] == 1 + int(logged)
    assert writes["client_only"] == int(not logged) and not writes["server_only"]
    example, = writes["examples"]
    assert example["client"]["id"] == 2 and example["client"]["error"] == "ReadTimeout"
    assert example["client"]["stage_errors"][0]["stage"] == "http11.receive_response_headers"
    assert example["client"]["headers_wait_us"] is not None
    assert not writes["complete"] and writes["slow_upsert_count"] == int(logged)
    if logged:
        assert example["server"]["status"] == 200 and example["server"]["seconds"] == 5.2
    else:
        assert example["server"] is None
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("family", ["retrieval", "mixed"])
def test_write_ids_have_a_separate_namespace_and_must_cover_the_whole_load(family):
    traces, logs = [], []
    size = UPSERT_COUNTS[family]
    for i, mode in enumerate(MODES[family]):
        name = PREFIXES[family] + f"{i:032x}"
        report = QueryTrace(family, mode, name, correlate_upserts=True).report
        report["queries"] = [observation(n) for n in range(1, COUNTS[family] + 1)]
        report["upserts"].update(attempts=size, connect_started=size)
        traces.append(report)
        logs.extend(line(name, n) for n in range(1, COUNTS[family] + 1))
        logs.extend(write_line(name, n) for n in range(size, 0, -1))

    def summary(extra):
        return summarize(BytesIO(b"".join(logs[:-1]) + extra), family=family, traces=traces)

    good = summary(logs[-1])
    assert good["client_correlation_verified"] and not good["production_approved"]
    assert all(c["upsert_correlation"]["matched"] == size for c in good["correlation"])
    assert not summary(b"")["client_correlation_verified"]
    assert not summary(write_line(name, 1, status=503))["client_correlation_verified"]
    assert not summary(logs[-1] + write_line(PREFIXES[family] + "f" * 32, 1))["client_correlation_verified"]
    for extra in (write_line(name, size + 1), logs[-1].replace(b"rag-upsert/1", b"private")):
        result = summary(extra)
        writes = result["correlation"][-1]["upsert_correlation"]
        assert not result["client_correlation_verified"] and not writes["complete"]
        assert writes["client_only"] == writes["server_only"] == 1
        assert "private" not in json.dumps(result)
    traces[-1]["upserts"].update(attempts=size-1, connect_started=size-1)
    assert not summary(write_line(name, 1))["client_correlation_verified"]


def test_tagged_write_failures_stay_bounded_and_reject_ambiguous_evidence():
    probe = QueryTrace("mixed", "guarded", NAME, correlate_upserts=True)
    for _ in range(MAX_UPSERT_ERRORS + 1):
        probe(write_request(), lambda req: httpx.Response(503))
    row = probe.report
    result = summarize(BytesIO(write_line(NAME, 1, status=503)), traces=[row])
    writes = result["correlation"][0]["upsert_correlation"]
    assert len(writes["examples"]) == MAX_UPSERT_ERRORS
    assert writes["examples"][0]["server"]["status"] == 503
    assert writes["examples"][1]["server"] is None
    for data in (write_line(NAME, 1) * 2, write_line(NAME, MAX_UPSERTS + 1),
                 write_line(NAME, 1, seconds="nan")):
        with pytest.raises(ValueError):
            summarize(BytesIO(data), traces=[row])
    for bad in ({"connect_started": True}, {"with_stage_errors": -1}, {"attempts": MAX_UPSERTS + 1}):
        with pytest.raises(ValueError, match="client"):
            summarize(BytesIO(b""), traces=[dict(row, upserts=dict(row["upserts"], **bad))])
    other = QueryTrace("mixed", "optimized", "mixed_" + "b" * 32).report
    with pytest.raises(ValueError, match="client"):
        summarize(BytesIO(b""), traces=[other, row])
    row["upserts"]["examples"][0]["payload"] = "private"
    with pytest.raises(ValueError, match="client"):
        summarize(BytesIO(b""), traces=[row])


def test_write_overflow_and_hidden_stage_errors_prevent_verification():
    probe = QueryTrace("mixed", "guarded", NAME, correlate_upserts=True)
    sent = []

    def send(req):
        sent.append(req.headers["User-Agent"])
        if "trace" in req.extensions:
            req.extensions["trace"]("http11.send_request_body.failed", {"exception": httpx.WriteError("private")})
        return httpx.Response(200)

    for _ in range(MAX_UPSERTS + 1):
        probe(write_request(), send)
    assert len(sent) == MAX_UPSERTS + 1 and sent[-1] == "private"
    result = summarize(BytesIO(b""), traces=[probe.report])
    row, = result["correlation"]
    assert row["overflow"] and not row["complete"] and not row["upsert_correlation"]["complete"]
    assert row["client_upserts"]["with_stage_errors"] == MAX_UPSERTS
    assert "private" not in json.dumps(result)


def journal_probe(mode="guarded", name=NAME):
    return QueryTrace("mixed", mode, name, correlate_upserts=True, correlate_journal=True)


def journal_line(name, operation, number, **kwargs):
    suffix = b"/delete?wait=true" if operation == "delete" else b""
    return (line(name, number, **kwargs).replace(b"/points/query ", b"/points" + suffix + b" ")
            .replace(b"rag-probe/", f"rag-{operation}/".encode()))


def journal_request(operation):
    path = f"/collections/{NAME}/points" + ("/delete?wait=true" if operation == "delete" else "")
    return httpx.Request("POST", URL + path, headers={"User-Agent": "private"}, content=b"private")


@pytest.mark.parametrize("operation", ["retrieve", "delete"])
def test_mixed_journal_failures_are_paired_even_before_first_query(operation):
    probe = journal_probe()
    sent = []
    failure = httpx.ReadTimeout("private")

    def interrupt(req):
        sent.append(req.headers["User-Agent"])
        assert req.content == b"private"
        observe = req.extensions["trace"]
        observe("connection.connect_tcp.started", {})
        observe("http11.receive_response_headers.started", {})
        observe("http11.receive_response_headers.failed", {"exception": failure})
        raise failure

    with pytest.raises(httpx.ReadTimeout) as caught:
        probe(journal_request(operation), interrupt)
    assert caught.value is failure and sent == [f"rag-{operation}/1"]
    data = journal_line(NAME, operation, 1, seconds="5.1")
    result = summarize(BytesIO(data), traces=[probe.report])
    assert result["schema"] == "qdrant-server-query-summary-v5"
    assert not result["client_correlation_verified"] and not result["groups"]
    row, = result["correlation"]
    counters = row[f"client_{operation}s"]
    assert counters["failures"] == counters["with_stage_errors"] == counters["connect_started"] == 1
    pair = row[f"{operation}_correlation"]
    assert pair["matched"] == pair[f"slow_{operation}_count"] == 1 and not pair["complete"]
    sample, = pair["examples"]
    assert sample["client"]["error"] == "ReadTimeout"
    assert sample["client"]["headers_wait_us"] is not None
    assert sample["server"]["status"] == 200 and sample["server"]["seconds"] == 5.1
    assert "private" not in json.dumps(result)


def test_mixed_journal_matching_requires_exact_ids_status_and_counts_for_both_modes():
    traces, logs = [], []
    for index, mode in enumerate(MODES["mixed"]):
        name = PREFIXES["mixed"] + f"{index:032x}"
        trace = journal_probe(mode, name).report
        trace["queries"] = [observation(n) for n in range(1, 421)]
        trace["upserts"]["attempts"] = 1578
        logs.extend(line(name, n) for n in range(1, 421))
        logs.extend(write_line(name, n) for n in range(1, 1579))
        for op, size in [("retrieve", 807), ("delete", 15)]:
            trace[op + "s"]["attempts"] = size
            logs.extend(journal_line(name, op, n) for n in range(size, 0, -1))
        traces.append(trace)

    def summary(last):
        return summarize(BytesIO(b"".join(logs[:-1]) + last), traces=iter(traces))

    result = summary(logs[-1])
    assert result["client_correlation_verified"] and not result["production_approved"]
    for row in result["correlation"]:
        assert row["delete_correlation"]["matched"] == 15
        assert row["retrieve_correlation"]["matched"] == 807
        assert row["upsert_correlation"]["matched"] == 1578
    for replacement in (b"", journal_line(name, "delete", 1, status=503),
                        logs[-1].replace(b"rag-delete/", b"rag-retrieve/"),
                        journal_line(name, "delete", 16), logs[-1] + journal_line(NAME, "delete", 1)):
        assert not summary(replacement)["client_correlation_verified"]
    traces[-1]["retrieves"]["with_stage_errors"] = 1
    assert not summary(logs[-1])["client_correlation_verified"]


@pytest.mark.parametrize("op", ["delete", "retrieve"])
def test_mixed_journal_rejects_ambiguous_or_oversized_records(op):
    trace = journal_probe().report
    event = journal_line(NAME, op, 1)
    for bad in (event * 2, journal_line(NAME, op, MAX_UPSERTS + 1), journal_line(NAME, op, 1, seconds="nan")):
        with pytest.raises(ValueError):
            summarize(BytesIO(bad), traces=[trace])
    for change in ({"attempts": True}, {"attempts": MAX_UPSERTS + 1}, {"private": 1}):
        value = {**trace, op + "s": {**trace[op + "s"], **change}}
        with pytest.raises(ValueError):
            summarize(BytesIO(b""), traces=[value])
    with pytest.raises(ValueError):
        summarize(BytesIO(b""), traces=[trace, QueryTrace(
            "mixed", "optimized", PREFIXES["mixed"] + "b" * 32, correlate_upserts=True).report])


def test_journal_tracing_is_confined_to_the_exact_mixed_point_endpoints():
    with pytest.raises(ValueError):
        QueryTrace("retrieval", "legacy", PREFIXES["retrieval"] + "a" * 32,
                   correlate_upserts=True, correlate_journal=True)
    with pytest.raises(ValueError):
        QueryTrace("mixed", "guarded", NAME, correlate_journal=True)
    probe = journal_probe()
    path = f"/collections/{NAME}/points"
    for method, endpoint in [("POST", path + "/count"), ("POST", path + "/scroll"),
                             ("POST", path + "/delete/other"), ("GET", path), ("DELETE", path),
                             ("POST", path.replace(NAME, "other"))]:
        req = httpx.Request(method, URL + endpoint, headers={"User-Agent": "private"})
        probe(req, lambda r: httpx.Response(200))
        assert req.headers["User-Agent"] == "private" and "trace" not in req.extensions
    for key in ("upserts", "retrieves", "deletes"):
        assert probe.report[key]["attempts"] == 0


def test_qdrant_client_uses_independent_journal_ids_for_a_failed_undo(monkeypatch, tmp_path):
    from qdrant_client import QdrantClient, models

    isolated(monkeypatch)
    monkeypatch.chdir(tmp_path)
    output = trace_path("mixed", "guarded")
    output.parent.mkdir()
    sent = []

    def backend(req):
        sent.append(req.headers["User-Agent"])
        if req.url.path.endswith("/delete"):
            raise httpx.ReadTimeout("private", request=req)
        if req.method == "PUT":
            raise httpx.ReadTimeout("private", request=req)
        return httpx.Response(200, json={"status": "ok", "time": 0.0, "result": []})

    client = QdrantClient(url=URL, check_compatibility=False, transport=httpx.MockTransport(backend))
    try:
        with trace_queries(client, NAME, "guarded"):
            assert client.retrieve(NAME, ids=[1], with_vectors=True) == []
            with pytest.raises(ResponseHandlingException):
                client.upsert(NAME, [models.PointStruct(id=1, vector=[1.0])], wait=True)
            with pytest.raises(ResponseHandlingException):
                client.delete(NAME, models.PointIdsList(points=[1]), wait=True)
    finally:
        client.close()
    assert sent == ["rag-retrieve/1", "rag-upsert/1", "rag-delete/1"]
    logs = journal_line(NAME, "delete", 1) + write_line(NAME, 1) + journal_line(NAME, "retrieve", 1)
    result = summarize(BytesIO(logs), traces=read_traces("mixed"))
    row, = result["correlation"]
    assert not row["complete"] and not result["client_correlation_verified"]
    assert row["retrieve_correlation"]["matched"] == 1
    for op in ("upsert", "delete"):
        assert row[f"client_{op}s"]["failures"] == 1
        sample, = row[f"{op}_correlation"]["examples"]
        assert sample["server"]["status"] == 200 and sample["client"]["error"] == "ReadTimeout"
    assert "private" not in output.read_text("utf-8") and "private" not in json.dumps(result)
