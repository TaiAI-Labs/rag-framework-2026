"""Fail-closed cleanup diagnostics for isolated retrieval benchmark."""
import json
from types import SimpleNamespace

import pytest

from scripts.benchmark_retrieval_load import cleanup_isolated_collection


def fake_resources(delete_error=None, close_error=None):
    calls = []

    def delete(name):
        calls.append(("delete", name))
        if delete_error is not None:
            raise delete_error

    def close():
        calls.append(("close", None))
        if close_error is not None:
            raise close_error

    return SimpleNamespace(delete_collection=delete), SimpleNamespace(close=close), calls


def phases(capsys):
    return [json.loads(line.split(" ", 1)[1])
            for line in capsys.readouterr().err.splitlines()
            if line.startswith("RAG_LOAD_PHASE_FAILURE ")]


def test_cleanup_success(capsys):
    client, store, calls = fake_resources()
    cleanup_isolated_collection(client, "isolated", store, "combined_guarded", False)
    assert calls == [("delete", "isolated"), ("close", None)]
    assert phases(capsys) == []


def test_cleanup_only_failure_remains_failure(capsys):
    client, store, calls = fake_resources(TimeoutError("private sentinel"))
    with pytest.raises(TimeoutError):
        cleanup_isolated_collection(client, "isolated", store, "combined_guarded", False)
    assert calls == [("delete", "isolated"), ("close", None)]
    assert phases(capsys) == [{"mode": "combined_guarded", "phase": "delete_collection",
                               "exception": "TimeoutError", "cause": "NoneType"}]


def test_primary_failure_preserved_when_both_cleanup_steps_fail(capsys):
    client, store, calls = fake_resources(TimeoutError("delete"), OSError("close"))
    with pytest.raises(ValueError, match="primary"):
        try:
            raise ValueError("primary")
        finally:
            cleanup_isolated_collection(client, "isolated", store, "legacy", True)
    assert calls == [("delete", "isolated"), ("close", None)]
    assert [row["phase"] for row in phases(capsys)] == ["delete_collection", "close_store"]


def test_close_only_failure_remains_failure(capsys):
    client, store, calls = fake_resources(close_error=OSError("close"))
    with pytest.raises(OSError):
        cleanup_isolated_collection(client, "isolated", store, "legacy", False)
    assert calls == [("delete", "isolated"), ("close", None)]
    assert [row["phase"] for row in phases(capsys)] == ["close_store"]


def test_first_cleanup_failure_retained(capsys):
    client, store, calls = fake_resources(TimeoutError("delete"), OSError("close"))
    with pytest.raises(TimeoutError):
        cleanup_isolated_collection(client, "isolated", store, "legacy", False)
    assert calls == [("delete", "isolated"), ("close", None)]
    assert [row["phase"] for row in phases(capsys)] == ["delete_collection", "close_store"]
