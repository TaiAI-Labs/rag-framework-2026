"""Tests for benchmark-only phase instrumentation."""
import pytest
from scripts.benchmark_mixed_read_write import PhaseProfiler


def test_phase_profiler_preserves_result_and_exception():
    class Target:
        def operation(self, value):
            if value is None:
                raise ValueError("expected")
            return value + 1

    target = Target()
    profiler = PhaseProfiler()
    profiler.instrument(target, "operation", "test")
    assert target.operation(2) == 3
    with pytest.raises(ValueError, match="expected"):
        target.operation(None)
    row = profiler.report()["test"]
    assert row["calls"] == 2
    assert row["total_ms"] >= 0
    assert row["p95_ms"] >= 0


def test_instrument_writer_keeps_collection_identity():
    from types import SimpleNamespace
    from scripts.benchmark_mixed_read_write import instrument_writer

    def operation():
        return "unchanged"

    rag = SimpleNamespace(
        _refresh_retriever=operation, _drop_matching=operation,
        _index_loaded_documents=operation, _add_chunks_to_vector_store=operation,
        vector_store=SimpleNamespace(delete=operation, persist=operation,
                                     config=SimpleNamespace(collection_name="mixed_test")),
        _journal=SimpleNamespace(begin=operation, commit=operation),
    )
    profiler = instrument_writer(rag)
    assert rag.vector_store.config.collection_name == "mixed_test"
    assert rag._journal.commit() == "unchanged"
    assert profiler.report()["journal_commit"]["calls"] == 1


def test_timed_lock_records_failed_hold():
    from contextlib import nullcontext
    from types import SimpleNamespace
    import pytest
    from scripts.benchmark_mixed_read_write import TimedLock

    lock = TimedLock(SimpleNamespace(read=nullcontext))
    with pytest.raises(RuntimeError):
        with lock.read():
            raise RuntimeError("failed read")
    assert lock.report()["read"]["samples"] == 1



def _cleanup_fixture(failures):
    from types import SimpleNamespace

    calls = []

    def step(name):
        def operation(*args):
            calls.append(name)
            if name in failures:
                raise failures[name]
            if name == "delete_collection":
                return True
        return operation

    client = SimpleNamespace(delete_collection=step("delete_collection"))
    rag = SimpleNamespace(close_transaction_journal=step("close_journal"),
                          vector_store=SimpleNamespace(close=step("close_store")))
    return client, rag, calls


def test_mixed_cleanup_attempts_every_step_and_preserves_primary():
    from scripts.benchmark_mixed_read_write import cleanup_mixed_run

    client, rag, calls = _cleanup_fixture({"delete_collection": OSError(),
                                          "close_journal": ValueError(),
                                          "close_store": RuntimeError()})
    primary = TimeoutError("original reader failure")
    report = []
    with pytest.raises(TimeoutError) as raised:
        try:
            raise primary
        finally:
            cleanup_mixed_run(client, rag, "mixed_test", primary, report, {"mode": "guarded"}, None)
    assert raised.value is primary
    assert calls == ["delete_collection", "close_journal", "close_store"]
    assert [row["phase"] for row in report[0]["cleanup_errors"]] == calls
    assert report[0]["primary_failure_present"] is True
    assert report[0]["passed"] is False
    assert "completed_measurement" not in report[0]


@pytest.mark.parametrize("failed_phase", ["delete_collection", "close_journal", "close_store"])
def test_mixed_cleanup_rejects_completed_measurement(failed_phase):
    from scripts.benchmark_mixed_read_write import cleanup_mixed_run

    error = OSError("cleanup failed")
    client, rag, calls = _cleanup_fixture({failed_phase: error})
    report = []
    measurement = {"mode": "guarded", "reads": 100, "passed": True}
    with pytest.raises(OSError) as raised:
        cleanup_mixed_run(client, rag, "mixed_test", None, report, {"mode": "guarded"}, measurement)
    assert raised.value is error
    assert calls == ["delete_collection", "close_journal", "close_store"]
    assert report[0]["passed"] is False
    assert report[0]["primary_failure_present"] is False
    assert report[0]["completed_measurement"] == measurement
    assert report[0]["cleanup_errors"][0]["phase"] == failed_phase


def test_mixed_negative_delete_acknowledgement_preserves_original_failure():
    from scripts.benchmark_mixed_read_write import cleanup_mixed_run

    client, rag, calls = _cleanup_fixture({})
    client.delete_collection = lambda name: False
    primary = TimeoutError("reader")
    report = []
    with pytest.raises(TimeoutError) as failure:
        try:
            raise primary
        finally:
            cleanup_mixed_run(client, rag, "mixed_test", primary, report, {}, None)
    assert failure.value is primary and calls == ["close_journal", "close_store"]
    assert report[0]["primary_failure_present"] and not report[0]["passed"]
    assert [e["phase"] for e in report[0]["cleanup_errors"]] == ["delete_collection"]


def test_mixed_cleanup_success_does_not_emit_failure():
    from scripts.benchmark_mixed_read_write import cleanup_mixed_run

    client, rag, calls = _cleanup_fixture({})
    report = []
    cleanup_mixed_run(client, rag, "mixed_test", None, report, {}, {"passed": True})
    assert calls == ["delete_collection", "close_journal", "close_store"]
    assert report == []
