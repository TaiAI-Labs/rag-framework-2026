"""Transport probe is isolated and never silently retries failed requests."""
from concurrent.futures import Future
import errno
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from scripts.benchmark_mixed_read_write import settle_cycle
from scripts.qdrant_transport_diagnostics import (
    URL, benchmark_transport, error_summary, transport_metadata, transport_mode,
)
from src.core.vector_store import VectorStoreManager


def test_transport_default_and_invalid(monkeypatch):
    monkeypatch.delenv("RAG_BENCHMARK_QDRANT_TRANSPORT", raising=False)
    original = VectorStoreManager._qdrant_client
    with benchmark_transport():
        assert VectorStoreManager._qdrant_client is original
        assert transport_metadata()["limits_override"] is None
    monkeypatch.setenv("RAG_BENCHMARK_QDRANT_TRANSPORT", "invalid")
    with pytest.raises(ValueError):
        transport_mode()


@pytest.mark.parametrize("mode", ["no_keepalive", "retain"])
def test_transport_requires_isolated_ci(monkeypatch, mode):
    monkeypatch.setenv("RAG_BENCHMARK_QDRANT_TRANSPORT", mode)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(RuntimeError):
        with benchmark_transport():
            pass


@pytest.mark.parametrize("mode,capacity,idle", [("no_keepalive", 100, 0), ("retain", None, 100)])
def test_transport_preserves_default_timeout_and_rejects_other_hosts(monkeypatch, mode, capacity, idle):
    monkeypatch.setenv("RAG_BENCHMARK_QDRANT_TRANSPORT", mode)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RAG_LOAD_TEST_ISOLATED", "1")
    monkeypatch.delenv("QDRANT_API_KEY", raising=False)
    original = VectorStoreManager._qdrant_client
    with patch("qdrant_client.QdrantClient") as client:
        with benchmark_transport():
            store = VectorStoreManager("qdrant", url="http://127.0.0.1:6333")
            assert store._qdrant_client() is client.return_value
            kwargs = client.call_args.kwargs
            assert kwargs.keys() == {"url", "limits"}
            assert kwargs["url"] == URL
            assert kwargs["limits"].max_keepalive_connections == idle
            assert kwargs["limits"].max_connections == capacity
            metadata = transport_metadata()
            assert metadata["mode"] == mode
            assert metadata["limits_override"] == {
                "max_connections": capacity, "max_keepalive_connections": idle}
            with pytest.raises(ValueError):
                VectorStoreManager("qdrant", url="http://other.invalid:6333")._qdrant_client()
            with pytest.raises(ValueError):
                VectorStoreManager("qdrant", url=URL, api_key="test")._qdrant_client()
            store._store = SimpleNamespace(client=client.return_value)
            store._client_access.client = client.return_value
            assert store.sibling("one").sibling("two")._qdrant_client() is client.return_value
            assert store._qdrant_client() is client.return_value
            client.assert_called_once()
    assert VectorStoreManager._qdrant_client is original


@pytest.mark.parametrize("name,value", [
    ("QDRANT_API_KEY", "test"), ("QDRANT_URL", URL), ("RAG_LOAD_TEST_ISOLATED", "0"),
])
def test_retained_transport_rejects_environment_overrides(monkeypatch, name, value):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RAG_LOAD_TEST_ISOLATED", "1")
    monkeypatch.setenv("RAG_BENCHMARK_QDRANT_TRANSPORT", "retain")
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError):
        with benchmark_transport():
            pytest.fail("unexpected connection")


def test_error_summary_keeps_os_errno_without_request_content():
    from httpx import ReadError
    from qdrant_client.http.exceptions import ResponseHandlingException

    try:
        try:
            raise ReadError("private") from OSError(errno.EBADF, "private")
        except ReadError as inner:
            raise ResponseHandlingException(inner)
    except ResponseHandlingException as wrapped:
        details = error_summary(wrapped)
    assert details["exception"] == "ResponseHandlingException"
    assert details["cause"] == "ReadError"
    assert details["chain"][-1] == {"exception": "OSError", "errno": errno.EBADF}
    assert "private" not in json.dumps(details)


def test_error_summary_is_bounded_and_stops_on_cycles():
    root = ValueError("private")
    root.__context__ = root
    assert len(error_summary(root)["chain"]) == 1
    for _ in range(12):
        child = RuntimeError("private")
        child.__cause__ = root
        root = child
    assert len(error_summary(root)["chain"]) == 8


def test_concurrent_query_failures_have_separate_structured_records(capsys):
    from threading import Barrier
    from scripts.benchmark_retrieval_load import parse_worker_failure, run_level

    start = Barrier(8)

    def fail(*args, **kwargs):
        start.wait(timeout=10)
        raise RuntimeError("private") from OSError(errno.EBADF, "private")

    with pytest.raises(RuntimeError, match="private"):
        run_level(SimpleNamespace(hybrid_search=fail), [("secret", "doc-7", 7)] * 8, 8)
    stderr = capsys.readouterr().err
    assert "private" not in stderr and "secret" not in stderr
    failure = parse_worker_failure(stderr, "combined_guarded", 10000, 1)
    rows = failure["request_diagnostics"]
    assert len(rows) == 8
    assert all(row["workers"] == 8 and row["chain"][-1]["errno"] == errno.EBADF for row in rows)


def _future(value=None, error=None):
    result = Future()
    if error is None:
        result.set_result(value)
    else:
        result.set_exception(error)
    return result


def test_settle_cycle_preserves_success_order():
    errors = []
    assert settle_cycle([_future(1.0), _future(2.0)], _future([3.0]), errors) == ([1.0, 2.0], [3.0])
    assert errors == []


def test_settle_cycle_records_both_roles_and_raises_primary():
    primary = TimeoutError("read")
    errors = []
    with pytest.raises(TimeoutError) as caught:
        settle_cycle([_future(error=primary), _future(1.0)],
                     _future(error=RuntimeError("write")), errors)
    assert caught.value is primary
    assert [(e["role"], e["exception"]) for e in errors] == [
        ("reader", "TimeoutError"), ("writer", "RuntimeError")]


def test_settle_cycle_bounds_diagnostics_but_retains_writer():
    errors = []
    with pytest.raises(TimeoutError):
        settle_cycle([_future(error=TimeoutError()) for _ in range(40)],
                     _future(error=ValueError()), errors)
    assert len(errors) == 32
    assert errors[-1]["role"] == "writer"


def test_settle_cycle_writer_failure_never_passes():
    errors = []
    with pytest.raises(ValueError):
        settle_cycle([_future(1.0)], _future(error=ValueError()), errors)
    assert errors[0]["role"] == "writer"
