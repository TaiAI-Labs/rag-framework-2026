"""Bound undo work to the write window that has actually started."""
from contextlib import closing, contextmanager
import json
import sqlite3

from langchain_core.documents import Document
import pytest

from src.core.index_transaction import IndexJournal
from src.core.vector_store import VectorStoreManager, qdrant_point_id
from tests.fakes import fake_embeddings_manager
from tests.test_index_recovery_restart import counts


@contextmanager
def active_journal(path, store):
    with closing(IndexJournal(path, [store])) as journal:
        journal.begin()
        try:
            yield journal
        finally:
            if journal.active:
                journal.recover()


def records(tmp_path):
    # A separate connection can only see committed before-images.
    with closing(sqlite3.connect(tmp_path / "undo.sqlite3")) as db:
        return [json.loads(data) for (data,) in db.execute("SELECT data FROM undo ORDER BY seq")]


@pytest.mark.parametrize("precomputed", [False, True])
@pytest.mark.parametrize("interrupted_at", [1, 2, 3, 4, 5])
def test_only_started_windows_are_journaled_before_each_write(
    monkeypatch, tmp_path, precomputed, interrupted_at,
):
    manager = fake_embeddings_manager(dim=8)
    store = VectorStoreManager("qdrant", manager, persist_directory=str(tmp_path / "store"))
    path = tmp_path / "undo.sqlite3"
    docs = [Document(page_content=f"new {i}") for i in range(259)]
    ids = [f"key-{i}" for i in range(len(docs))]
    original = [ids[i] for i in (0, 64, 128, 255, 258)]
    vectors = manager.embed_documents([d.page_content for d in docs]) if precomputed else None
    try:
        store.add_documents([Document(page_content=k) for k in original], ids=original)
        client = store.store.client
        write = client.upsert
        attempts = []

        def verify_then_interrupt(*args, **kwargs):
            batch = [p.id for p in kwargs["points"]]
            attempts.append(batch)
            start = (len(attempts) - 1) * 64
            assert batch == [qdrant_point_id(k) for k in ids[start:start + 64]]
            captured = records(tmp_path)
            assert len(captured) == (len(attempts) + 1) // 2
            for i, record in enumerate(captured):
                keys = ids[i * 128:(i + 1) * 128]
                assert record["ids"] == [qdrant_point_id(k) for k in keys]
                assert {p["id"] for p in record["old"]} == {
                    qdrant_point_id(k) for k in original if k in keys
                }
            result = write(*args, **kwargs)
            if len(attempts) == interrupted_at:
                raise TimeoutError("lost write acknowledgement")
            return result

        with active_journal(path, store) as journal:
            with monkeypatch.context() as patch:
                patch.setattr(client, "upsert", verify_then_interrupt)
                with pytest.raises(TimeoutError, match="lost write"):
                    store.add_documents(docs, ids=ids, vectors=vectors)
            assert len(attempts) == interrupted_at
            before = records(tmp_path)
            with monkeypatch.context() as patch:
                def fail_delete(*args, **kwargs):
                    raise TimeoutError("rollback unavailable")

                patch.setattr(client, "delete", fail_delete)
                with pytest.raises(TimeoutError, match="rollback unavailable"):
                    journal.recover()
            assert journal.blocked and records(tmp_path) == before
        store.close()
        with closing(IndexJournal(path, [store])) as reopened:
            assert not reopened.blocked and counts(tmp_path) == (0, 0)
            assert sorted(d.page_content for d in store.get_all_documents()) == sorted(original)
    finally:
        store.close()


@pytest.mark.parametrize("failure", ["read", "journal"])
def test_capture_failure_in_later_window_never_writes_that_window(monkeypatch, tmp_path, failure):
    store = VectorStoreManager("qdrant", fake_embeddings_manager(), url=":memory:")
    try:
        with active_journal(tmp_path / "undo.sqlite3", store) as journal:
            client = store.store.client
            method = "retrieve" if failure == "read" else "_append"
            target = client if failure == "read" else journal
            capture = getattr(target, method)
            observed = []

            def fail_second(*args, **kwargs):
                observed.append(store.count())
                if len(observed) == 2:
                    raise OSError("capture failed")
                return capture(*args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(target, method, fail_second)
                with pytest.raises(OSError, match="capture failed"):
                    store.add_documents([Document(page_content=str(i)) for i in range(260)])
            assert observed == [0, 128]
            assert store.count() == 128 and counts(tmp_path) == (1, 1)
            assert journal.recover()
            assert store.count() == 0 and counts(tmp_path) == (0, 0)
    finally:
        store.close()
