"""Synthetic, read-only counter tests, without a service or Docker daemon."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.packed_server_state import (
    PHASES, ServerState, collection_state, group_path, interval, validate_state,
)

CID = "a"*64


def test_service_group_ownership():
    assert group_path(f"0::/system.slice/docker-{CID}.scope", CID).name == f"docker-{CID}.scope"
    assert group_path(f"0::/docker/{CID}", CID).name == CID
    for bad in ("0::/", "0::/docker/unknown", f"0::/../{CID}", f"3:cpu:/{CID}"):
        with pytest.raises(ValueError):
            group_path(bad, CID)


def counter(t):
    return dict(wall_ns=t*10**9, client_ns=t*250_000_000, usage_usec=t*3_500_000,
                throttled_usec=0, ticks=400*t, busy=380*t, steal=4*t)


def test_delta_in_core_equivalents():
    cpu = interval(counter(1), counter(3))
    assert cpu == dict(seconds=2, client_cores=0.25, qdrant_cores=3.5,
                       host_busy_pct=95, host_steal_pct=1, throttled_usec=0)
    for t in (0, 1):
        with pytest.raises(ValueError):
            interval(counter(1), counter(t))
    with pytest.raises(ValueError):
        interval(counter(1), dict(counter(2), usage_usec=1))


def client_fixture():
    client = Mock()
    info = client.get_collection.return_value
    info.status, info.optimizer_status = "green", "ok"
    info.indexed_vectors_count, info.points_count, info.segments_count = 77777, 100000, 5
    info.config.optimizer_config.indexing_threshold = 10000
    client.get_optimizations.return_value = SimpleNamespace(
        running=[], summary=SimpleNamespace(queued_optimizations=0))
    return client


def test_old_server_reports_unknown_queue_separately():
    client = client_fixture()
    state = collection_state(client, "synthetic", False)
    assert state["queued"] is state["running"] is None
    client.get_optimizations.assert_not_called()
    client.get_collection.return_value.optimizer_status = {"error": "do not export"}
    assert collection_state(client, "synthetic", True)["optimizer"] == "error"


@pytest.mark.parametrize("version", ["1.16.2", "1.17.0", "1.20.0"])
def test_checkpoints(monkeypatch, tmp_path, version):
    client = client_fixture()
    client.info.return_value.version = version
    (tmp_path/"cpu.max").write_text("max 100000")
    monkeypatch.setenv("QDRANT_DIAGNOSTIC_CONTAINER", CID)
    monkeypatch.setattr("scripts.packed_server_state.service_group", lambda _: tmp_path)
    ticks = iter(range(80))
    monkeypatch.setattr("scripts.packed_server_state.counters", lambda _: counter(next(ticks)))
    monitor = ServerState(client, "synthetic")
    for phase in PHASES:
        client.get_collection.return_value.status = "yellow" if phase == "ingested" else "green"
        monitor.sample(phase)
    validate_state(monitor.report)
    assert monitor.report["quota_cores"] is None
    assert all(s["cpu"]["seconds"] == 1 for s in monitor.report["samples"])
    assert client.get_optimizations.call_count == (0 if version == "1.16.2" else len(PHASES))
    sample = monitor.report["samples"][-1]
    for key, field, value in [("collection", "optimizer", "error"), ("collection", "indexed", -1),
                              ("cpu", "host_busy_pct", 105), ("cpu", "qdrant_cores", float("nan")),
                              ("cpu", "seconds", 0), ("cpu", "qdrant_cores", 0)]:
        prior = sample[key][field]
        sample[key][field] = value
        with pytest.raises(ValueError):
            validate_state(monitor.report)
        sample[key][field] = prior
    monitor.report["samples"].pop()
    with pytest.raises(ValueError):
        validate_state(monitor.report)
