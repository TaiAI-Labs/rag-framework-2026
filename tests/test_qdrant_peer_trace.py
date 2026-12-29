"""The isolated mixed v8 probe distinguishes a peer signal from a local pool close."""
from io import BytesIO
import json
import select
import socket
from types import SimpleNamespace

import httpcore
import pytest
from qdrant_client.http.exceptions import ResponseHandlingException

from scripts import qdrant_connection_trace as monitor
from scripts.qdrant_connection_trace import ConnectionTrace, mixed_case
from scripts.qdrant_query_trace import MAX_TRACE_BYTES, MODES, URL, trace_queries
from scripts.qdrant_server_query_summary import read_traces, summarize
from tests.test_qdrant_mixed_connection_trace import RESPONSE, client, enable, mixed_report
from tests.test_qdrant_query_trace import (
    NAME, journal_line, journal_request, line, request, write_line, write_request,
)


def setup_peer(monkeypatch, tmp_path):
    enable(monkeypatch, tmp_path)
    monkeypatch.setenv("RAG_BENCHMARK_CONNECTION_TRACE", "mixed_peer")


def socket_owner(sock):
    def info(key):
        assert key == "socket"
        return sock

    stream = SimpleNamespace(get_extra_info=info)
    return SimpleNamespace(_connection=SimpleNamespace(_network_stream=stream))


@pytest.mark.skipif(not hasattr(select, "POLLRDHUP"), reason="Linux poll flags required")
def test_real_shutdown_signal_does_not_consume_pending_bytes():
    reader, writer = socket.socketpair()
    with reader, writer:
        owner = socket_owner(reader)
        assert monitor._peer_state(owner) == "clear"
        writer.sendall(b"untouched")
        assert monitor._peer_state(owner) == "clear"
        assert monitor._peer_state(owner, failed=True) == "readable"
        writer.shutdown(socket.SHUT_WR)
        assert monitor._peer_state(owner) == "read_hangup"
        assert reader.recv(9) == b"untouched"
    assert monitor._peer_state(owner) is None


@pytest.mark.parametrize("flags,closed,expected", [
    (0, False, "clear"), (1, False, "read_hangup"), (3, False, "hangup"),
    (7, False, "error"), (8, False, None), (1, True, None), (16, False, None),
])
def test_status_only_poll_is_nonblocking_and_discards_recycled_descriptors(monkeypatch, flags, closed, expected):
    sock = SimpleNamespace(fileno=lambda: -1 if closed else 1234)

    class Poll:
        def register(self, target, mask):
            assert target is sock and mask == 1

        def poll(self, timeout):
            assert timeout == 0
            return [(1234, flags)] if flags else []

    monkeypatch.setattr(monitor, "select", SimpleNamespace(
        poll=Poll, POLLRDHUP=1, POLLHUP=2, POLLERR=4, POLLNVAL=8))
    assert monitor._peer_state(socket_owner(sock)) == expected


@pytest.mark.parametrize("operation", ["query", "upsert", "retrieve", "delete"])
def test_fresh_header_timeout_samples_readiness_once_and_retains_server_success(
        monkeypatch, tmp_path, operation):
    setup_peer(monkeypatch, tmp_path)
    polls = []

    def poll(outer, *, failed=False):
        polls.append((outer._connection._request_count, failed))
        return "readable"

    def timeout(*args, **kwargs):
        raise httpcore.ReadTimeout("private")

    monkeypatch.setattr(monitor, "_peer_state", poll)
    monkeypatch.setattr(httpcore.MockStream, "read", timeout)
    if operation == "query":
        req, log = request(), line(NAME, 1)
    elif operation == "upsert":
        req, log = write_request(), write_line(NAME, 1)
    else:
        req, log = journal_request(operation), journal_line(NAME, operation, 1)
    with client([]) as (api, owner), pytest.raises(ResponseHandlingException):
        with trace_queries(owner, NAME, "guarded"), mixed_case(0, "reader", 0):
            api.middleware(req, api.send_inner)
    report, = read_traces("mixed")
    group, = summarize(BytesIO(log), traces=[report])["correlation"]
    assert polls == [(1, True)] and group["connections"]["peer"]["reused"] == 0
    assert not group["complete"] and "private" not in json.dumps(group)
    if operation == "query":
        example, = group["examples"]
        assert example["client"]["connection"]["peer"] == {
            "send": None, "headers_start": None, "headers_failed": "readable"}
    else:
        example, = group[operation + "_correlation"]["examples"]
        assert example["client"]["headers_failed_peer"] == "readable"
        report[operation + "s"]["examples"][0]["headers_failed_peer"] = "private"
        with pytest.raises(ValueError, match="peer"):
            summarize(BytesIO(log), traces=[report])
    assert example["client"]["error"] == "ReadTimeout" and example["server"]["status"] == 200


@pytest.mark.parametrize("stages,first", [
    (["read_hangup"] * 3, "send"),
    (["clear", "read_hangup", "read_hangup"], "headers_start"),
    (["clear", "clear", "read_hangup"], "headers_failed"),
    (["clear", "clear", "error"], None),
    ([None, None, None], None),
])
def test_reused_eof_keeps_first_signal_and_previous_query_without_masking_failure(
        monkeypatch, tmp_path, stages, first):
    setup_peer(monkeypatch, tmp_path)
    samples = iter(stages)
    monkeypatch.setattr(monitor, "_peer_state", lambda outer, **kw: next(samples))
    with client([RESPONSE, b""]) as (api, owner):
        original = api.middleware
        with pytest.raises(ResponseHandlingException):
            with trace_queries(owner, NAME, "optimized"):
                with mixed_case(1, "reader", 14):
                    api.middleware(request(), api.send_inner)
                with mixed_case(1, "reader", 26):
                    api.middleware(request(), api.send_inner)
        assert api.middleware is original
    report, = read_traces("mixed")
    a, b = report["queries"]
    assert report["schema"] == 8 and report["connection_trace_available"]
    assert a["connection"]["peer"] == dict.fromkeys(monitor.PEER_STAGES)
    assert b["connection"]["peer"] == dict(zip(monitor.PEER_STAGES, stages))
    assert b["error"] == "RemoteProtocolError" and not b["connect_started"]
    result = summarize(BytesIO(line(NAME, 1)), traces=[report])
    assert result["schema"] == "qdrant-server-query-summary-v8"
    assert not result["client_correlation_verified"] and not result["production_approved"]
    group, = result["correlation"]
    stats = group["connections"]
    assert stats["active_pool_closes"] == 0 and stats["peer"]["reused"] == 1
    assert stats["peer"]["missing"] == int(None in stages)
    assert stats["peer"]["first_read_hangup"] == {k: int(k == first) for k in monitor.PEER_STAGES}
    example, = group["examples"]
    assert example["client"] == b and example["server"] is None
    assert example["previous_query_id"] == 1 and example["previous_server"]["status"] == 200
    assert example["previous_body_to_send_ns"] == b["connection"]["send_ns"] - a["connection"]["body_complete_ns"]
    assert "private" not in json.dumps([result, report])


@pytest.mark.parametrize("operation", ["upsert", "retrieve", "delete"])
def test_only_the_immediate_point_predecessor_can_supply_the_response_gap(
        monkeypatch, tmp_path, operation):
    setup_peer(monkeypatch, tmp_path)
    monkeypatch.setattr(monitor, "_peer_state", lambda outer, **kw: "clear")
    point = write_request() if operation == "upsert" else journal_request(operation)
    point.headers["Connection"] = "keep-alive"
    with client([RESPONSE] * 3 + [b""]) as (api, owner):
        with pytest.raises(ResponseHandlingException):
            with trace_queries(owner, NAME, "guarded"):
                with mixed_case(0, "reader", 0):
                    api.middleware(request(), api.send_inner)
                api.middleware(point, api.send_inner)
                with mixed_case(0, "reader", 1):
                    api.middleware(request(), api.send_inner)
                with mixed_case(0, "reader", 2):
                    api.middleware(request(), api.send_inner)
    report, = read_traces("mixed")
    a, b, c = (row["connection"] for row in report["queries"])
    assert [a["request_no"], b["request_no"], c["request_no"]] == [1, 3, 4]
    prior = b["previous_point"]
    assert prior["operation"] == operation and prior["id"] == 1
    assert a["body_complete_ns"] <= prior["body_complete_ns"] <= b["send_ns"]
    assert c["previous_point"] is None
    logs = write_line(NAME, 1) if operation == "upsert" else journal_line(NAME, operation, 1)
    group, = summarize(BytesIO(logs + line(NAME, 1)), traces=[report])["correlation"]
    assert group["connections"]["peer"]["previous_points"] == group["connections"]["peer"]["previous_queries"] == 1
    missing, failed = group["examples"]
    assert missing["previous_query_id"] is None and missing["previous_server"]["status"] == 200
    assert missing["previous_body_to_send_ns"] == b["send_ns"] - prior["body_complete_ns"]
    assert failed["previous_query_id"] == 2 and failed["previous_server"] is None


def test_untagged_intervening_request_breaks_the_link_and_no_poll_means_unknown(monkeypatch, tmp_path):
    setup_peer(monkeypatch, tmp_path)
    monkeypatch.setattr(monitor, "select", SimpleNamespace())
    with client([RESPONSE] * 3) as (api, owner):
        with trace_queries(owner, NAME, "guarded"):
            api.middleware(journal_request("retrieve"), api.send_inner)
            api._client.get(URL + "/unrelated")
            with mixed_case(0, "reader", 2):
                api.middleware(request(), api.send_inner)
    report, = read_traces("mixed")
    row, = report["queries"]
    assert row["status"] == 200 and row["connection"]["request_no"] == 3
    assert row["connection"]["previous_point"] is None
    group, = summarize(BytesIO(b""), traces=[report])["correlation"]
    assert group["connections"]["peer"]["unknown_predecessors"] == 1
    assert group["connections"]["peer"]["missing"] == 1
    assert group["examples"][0]["previous_body_to_send_ns"] is None
    assert group["examples"][0]["previous_server"] is None


def peer_report(name=NAME, mode="guarded", count=2):
    report = mixed_report(name, mode, count)
    report["schema"] = 8
    for row in report["queries"]:
        row["connection"].update(previous_point=None, peer={
            "send": "clear", "headers_start": "clear", "headers_failed": None,
        })
    return report


def test_full_mixed_coverage_needs_reuse_samples_even_when_every_status_is_ok():
    reports, raw = [], []
    for n, mode in enumerate(MODES["mixed"]):
        name = f"mixed_{n:032x}"
        report = peer_report(name, mode, 420)
        reports.append(report)
        assert len(json.dumps(report)) < MAX_TRACE_BYTES
        raw.extend(line(name, i) for i in range(1, 421))
        raw.extend(write_line(name, i) for i in range(1, 1579))
        for op, total in (("retrieve", 807), ("delete", 15)):
            raw.extend(journal_line(name, op, i) for i in range(1, total + 1))
    logs = b"".join(raw)
    assert summarize(BytesIO(logs), traces=reports)["client_correlation_verified"]
    item = reports[0]["queries"][-1]["connection"]
    item["peer"]["headers_start"] = None
    result = summarize(BytesIO(logs), traces=reports)
    assert not result["client_correlation_verified"]
    group = result["correlation"][0]
    assert not group["connections"]["complete"] and group["connections"]["peer"]["sampled"] == 419
    item["peer"]["headers_start"] = "read_hangup"
    group = summarize(BytesIO(logs), traces=reports)["correlation"][0]
    assert group["examples"][0]["client"]["id"] == 420
    assert group["connections"]["peer"]["with_signals"] == 1 and not group["client_failures"]


@pytest.mark.parametrize("change", [
    {"peer": None}, {"peer": {}}, {"peer": {"send": "private", "headers_start": "clear", "headers_failed": None}},
    {"peer": {"send": True, "headers_start": "clear", "headers_failed": None}},
    {"peer": {"send": "readable", "headers_start": "clear", "headers_failed": None}},
    {"peer": {"send": "clear", "headers_start": "clear", "headers_failed": "error"}},
    {"peer": {"send": "clear", "headers_start": "clear", "headers_failed": None, "fd": 123}},
    {"previous_point": "private"}, {"previous_point": {}},
    {"previous_point": {"operation": "delete", "id": 16, "body_complete_ns": 0}},
    {"previous_point": {"operation": "private", "id": 1, "body_complete_ns": 0}},
    {"previous_point": {"operation": "upsert", "id": True, "body_complete_ns": 0}},
    {"previous_point": {"operation": "retrieve", "id": 1, "body_complete_ns": 1}},
    {"previous_point": {"operation": "retrieve", "id": 1, "body_complete_ns": 0, "extra": "private"}},
])
def test_invalid_peer_evidence_rejected_before_export(change):
    report = peer_report()
    report["queries"][0]["connection"].update(change)
    with pytest.raises(ValueError, match="peer|point"):
        summarize(BytesIO(b""), traces=[report])


def test_no_reuse_evidence_for_a_fresh_connection_or_competing_predecessors():
    report = peer_report()
    a, b = report["queries"]
    a["connection"]["request_no"] = 1
    a["connect_started"] = True
    with pytest.raises(ValueError, match="peer"):
        summarize(BytesIO(b""), traces=[report])
    a["connection"]["peer"] = dict.fromkeys(monitor.PEER_STAGES)
    point = {"operation": "delete", "id": 1, "body_complete_ns": 90_000}
    b["connection"].update(request_no=2, previous_point=point)
    with pytest.raises(ValueError, match="point"):
        summarize(BytesIO(b""), traces=[report])
    b["connection"]["request_no"] = 3
    point["body_complete_ns"] = 79_000
    with pytest.raises(ValueError, match="timing"):
        summarize(BytesIO(b""), traces=[report])


def test_duplicate_point_claim_outside_example_limit_is_rejected():
    report = peer_report(count=40)
    for i in (0, 39):
        report["queries"][i]["connection"].update(id=10 + i, previous_point={
            "operation": "retrieve", "id": 3, "body_complete_ns": 0,
        })
    with pytest.raises(ValueError, match="point"):
        summarize(BytesIO(b""), traces=[report])


def test_signals_on_matched_queries_cannot_hide_a_later_missing_request():
    report = peer_report(count=40)
    for row in report["queries"]:
        row["connection"]["peer"]["headers_start"] = "hangup"
    logs = b"".join(line(NAME, i) for i in range(1, 40))
    group, = summarize(BytesIO(logs), traces=[report])["correlation"]
    assert group["connections"]["peer"]["with_signals"] == 40
    assert len(group["examples"]) == 32
    assert group["examples"][0]["client"]["id"] == 40
    assert group["examples"][0]["server"] is None


def test_peer_scope_and_schema_isolation(monkeypatch, tmp_path):
    setup_peer(monkeypatch, tmp_path)
    with pytest.raises(ValueError, match="mixed"):
        ConnectionTrace(observe_peer=True)
    with pytest.raises(ValueError, match="trace"):
        summarize(BytesIO(b""), traces=[peer_report(), mixed_report("mixed_" + "b" * 32, "optimized")])
    monkeypatch.setenv("QDRANT_API_KEY", "private")
    with client([RESPONSE]) as (_, owner), pytest.raises(RuntimeError, match="isolated"):
        with trace_queries(owner, NAME, "guarded"):
            pytest.fail("credentials must disable the mixed observer")
