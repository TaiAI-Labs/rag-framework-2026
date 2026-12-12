"""No network requests, Docker service, credentials or external corpus needed."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import benchmark_group_index as bench
from scripts import group_index_probe as probe
from scripts.packed_latency import PHASES as TIME_KEYS
from scripts.packed_server_state import PHASES
from tests.test_packed_server import reports

NAME = "load_test_" + "a"*32
MEM = {"anon": 50, "file": 40, "current": 100, "peak": 110}


def fake_client():
    client = Mock()
    client.count.return_value.count = 0
    client.get_collection.return_value.payload_schema = {}

    def create(**kwargs):
        client.get_collection.return_value.payload_schema = {
            probe.FIELD: SimpleNamespace(data_type="integer", points=0)}
        return SimpleNamespace(status="completed")

    client.create_payload_index.side_effect = create
    return client


@pytest.mark.parametrize("arm", probe.ARMS)
def test_fresh_schema_and_exact_counts(monkeypatch, arm):
    pytest.importorskip("qdrant_client")
    client = fake_client()
    monkeypatch.setattr(probe, "GroupMonitor", Mock())
    monkeypatch.setattr(probe, "memory", lambda _: MEM)
    p = probe.GroupProbe(arm)
    p.prepare(client, NAME)
    if arm == "integer":
        client.create_payload_index.assert_called_once_with(
            collection_name=NAME, field_name="metadata.group", field_schema="integer", wait=True)
        client.get_collection.return_value.payload_schema[probe.FIELD].points = probe.SIZE
    else:
        client.create_payload_index.assert_not_called()
    client.count.side_effect = [SimpleNamespace(count=n) for n in (1000, 1000, 1000, 0)]
    assert p.finish(Mock(), client, NAME)["arm"] == arm
    client.count.side_effect = [SimpleNamespace(count=1000)] * 4
    with pytest.raises(ValueError, match="counts"):
        p.finish(Mock(), client, NAME)


@pytest.mark.parametrize("case", ["wrong_name", "not_empty", "already_indexed", "other_schema"])
def test_no_changes_to_unexpected_collection(case):
    pytest.importorskip("qdrant_client")
    client = fake_client()
    if case == "not_empty":
        client.count.return_value.count = 1
    if case == "already_indexed":
        client.get_collection.return_value.payload_schema = {
            probe.FIELD: SimpleNamespace(data_type="integer", points=0)}
    if case == "other_schema":
        client.get_collection.return_value.payload_schema = {"group": Mock()}
    with pytest.raises(ValueError):
        probe.GroupProbe("integer").prepare(client, "default" if case == "wrong_name" else NAME)
    client.create_payload_index.assert_not_called()


def test_memory_fields(tmp_path):
    for key, value in {"current": "100", "peak": "110", "stat": "anon 50\nfile 40\nkernel 10"}.items():
        (tmp_path/("memory."+key)).write_text(value)
    assert probe.memory(tmp_path) == MEM


def test_isolation_before_docker(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    docker = Mock()
    monkeypatch.setattr(bench.subprocess, "check_output", docker)
    with pytest.raises(RuntimeError), bench.fresh_server():
        pytest.fail("must not run")
    docker.assert_not_called()


def test_only_dispose_owned_service_even_if_worker_fails(monkeypatch):
    monkeypatch.setattr(bench, "require_isolation", lambda: None)
    cid = "d"*64
    docker = Mock()
    monkeypatch.setattr(bench.subprocess, "check_output", Mock(return_value=cid))
    monkeypatch.setattr(bench.subprocess, "run", docker)
    http = Mock()
    http.return_value.getresponse.return_value.status = 200
    monkeypatch.setattr(bench.http.client, "HTTPConnection", http)
    with pytest.raises(ValueError, match="injected"), bench.fresh_server() as received:
        assert received == cid
        raise ValueError("injected")
    assert docker.call_count == 1 and docker.call_args.args[0] == ["docker", "stop", cid]


def rankings():
    return [[(i % 80 * 7919 + 17 + j*100) % 100000 for j in range(5)] for i in range(560)]


def test_target_retained_despite_order_and_membership_changes():
    left, right = rankings(), rankings()
    right[0].reverse()
    right[1][-1] += 100
    assert probe.ranking_comparison(left, right) == {
        "queries": 560, "same_top1": 559, "same_order": 558, "same_set": 559,
        "common_slots": 2799, "same_target_rank": 559}


@pytest.mark.parametrize("change", [
    lambda r: r.pop(), lambda r: r[1].pop(), lambda r: r[2].__setitem__(1, r[2][0]),
    lambda r: r[0].__setitem__(0, 617), lambda r: r[0].__setitem__(2, 42),
    lambda r: r[0].__setitem__(3, 100017),
])
def test_bad_rankings_rejected(change):
    rows = rankings()
    change(rows)
    with pytest.raises(ValueError):
        probe.validate_rankings(rows)


def make_arm(engine, arm):
    row = reports()[0]
    row["engine"] = engine
    for level in row["levels"]:
        level.update(throughput_qps=80, wall_seconds=1, client_cpu_seconds=0.2)
    timing = dict.fromkeys((*TIME_KEYS, "bm25_cpu", "rest_cpu", "sort_filter_cpu", "server"), 1)
    timing["total"] = len(TIME_KEYS)
    row["latency"] = [{"level": row["levels"][-1], "timing": {
        "requests": 80, "mean_ms": timing, "slowest_four_mean_ms": timing,
        "independent_p95_ms": timing, "at_total_p95_ms": timing}} for _ in range(3)]
    row["payload"] = {"arm": arm, "field": probe.FIELD, "create_seconds": int(arm == "integer"),
                      "empty_bytes": MEM.copy(), "filtered_counts": [1000, 1000, 1000, 0]}
    row["server_state"] = {"logical_cpus": 4, "version": "1.20.3", "samples": [
        {"phase": phase, "memory_bytes": MEM.copy(), "payload_schema": {
            "type": arm, "points": 100000 if arm == "integer" else 0},
         "cpu": {"seconds": 1.1, "qdrant_cores": 3, "client_cores": 0.2,
                 "host_busy_pct": 90, "host_steal_pct": 0},
         "collection": {"status": "green", "optimizer": "ok", "segments": 3,
                        "points": 100000, "indexed": 80000, "queued": 0, "running": 0}}
        for phase in PHASES]}
    return row


@pytest.mark.parametrize("replica", (1, 2))
def test_reversed_groups_and_repeat_controls(replica):
    layout = bench.order(replica)
    assert len(layout) == 8 and layout[0] != bench.order(3-replica)[0]
    rows = [make_arm(*args) for args in layout]
    result = bench.compare(rows, [rankings() for _ in rows], replica)
    assert result["all_ordered_top5_equal"]
    assert len(result["same_schema_repeats"]) == len(result["paired"]) == 4
    for pair in result["paired"]:
        a, b = pair["control"], pair["indexed"]
        assert layout[a] == (pair["engine"], "absent")
        assert layout[b] == (pair["engine"], "integer")
        assert pair["levels"][-1]["ratios"]["server_cpu_ms"] == 1


@pytest.mark.parametrize("change", [
    lambda r: r["payload"].update(arm="absent"),
    lambda r: r["payload"].update(create_seconds=float("nan")),
    lambda r: r["payload"].update(field="group"),
    lambda r: r["server_state"]["samples"][5]["payload_schema"].update(points=100),
    lambda r: r["server_state"]["samples"][3]["memory_bytes"].update(peak=1),
    lambda r: r["server_state"]["samples"][0]["memory_bytes"].update(anon=True),
])
def test_bad_arm_rejected(change):
    row = make_arm("packed", "integer")
    change(row)
    with pytest.raises(ValueError):
        bench.validate_arm(row, "packed", "integer")
