"""Loss of the Qdrant response during rollback must not lose the undo log."""
from contextlib import closing
import os
import sqlite3
import uuid

import pytest
from langchain_core.documents import Document

from src.core.index_transaction import IndexJournal, IndexRecoveryRequired
from src.core.qdrant_access import require_completed
from src.core.vector_store import VectorStoreManager
from tests.test_graph_index import make_rag


def pipeline(monkeypatch, tmp_path, **kwargs):
    return make_rag(
        monkeypatch, tmp_path, provider="qdrant", use_graph=False,
        transaction_journal_path=str(tmp_path / "undo.sqlite3"), **kwargs,
    )[0]


def counts(tmp_path):
    with closing(sqlite3.connect(tmp_path / "undo.sqlite3")) as db:
        return (db.execute("SELECT COUNT(*) FROM tx").fetchone()[0],
                db.execute("SELECT COUNT(*) FROM undo").fetchone()[0])


def test_released_lease_cannot_clear_the_replacement_owners_work(monkeypatch, tmp_path):
    stale = pipeline(monkeypatch, tmp_path)
    stale.close_transaction_journal()
    stale.close_transaction_journal()
    stale.vector_store.close()
    current = pipeline(monkeypatch, tmp_path)
    try:
        with pytest.raises(IndexRecoveryRequired):
            stale.list_documents()
        with pytest.raises(IndexRecoveryRequired):
            stale._journal.begin()
        current._journal.begin()
        current.vector_store.add_documents([Document(page_content="new")], ids=["1"])
        assert counts(tmp_path) == (1, 1)
        with pytest.raises(IndexRecoveryRequired):
            stale._journal.recover()
        assert counts(tmp_path) == (1, 1)
        current._journal.commit()
        assert current.vector_store.count() == 1
    finally:
        if current._journal.active:
            current._journal.recover()
        current.close_transaction_journal()
        current.vector_store.close()


def test_released_lease_cannot_serve_a_stale_document(monkeypatch, tmp_path):
    owner = pipeline(monkeypatch, tmp_path)
    try:
        owner.add_texts(["committed"], metadatas=[{"source": "original.txt"}])
        assert owner.document_text("original.txt")["text"] == "committed"
        owner.close_transaction_journal()
        with pytest.raises(IndexRecoveryRequired, match="lease"):
            owner.document_text("original.txt")
    finally:
        owner.close_transaction_journal()
        owner.vector_store.close()


def test_failed_restore_releases_owned_client_even_with_live_traceback(monkeypatch, tmp_path):
    def fail(self, **kwargs):
        _ = self.vector_store.store
        raise RuntimeError("simulated cold start failure")

    with monkeypatch.context() as patch:
        patch.setattr("src.rag.advanced_rag.AdvancedRAG._restore_from_vector_store", fail)
        with pytest.raises(RuntimeError, match="cold start") as first:
            pipeline(monkeypatch, tmp_path)
    # Retaining a traceback must not keep the embedded Qdrant directory locked.
    reopened = pipeline(monkeypatch, tmp_path)
    try:
        assert first.value.__traceback__ is not None
        assert reopened.num_chunks == 0
    finally:
        reopened.close_transaction_journal()
        reopened.vector_store.close()


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
@pytest.mark.parametrize("created", [False, True])
def test_catalog_rebuild_after_collection_create_timeout(monkeypatch, tmp_path, server, created):
    """A lost create response must not acknowledge events or trigger a blind retry."""
    from qdrant_client import QdrantClient
    from src.core.index_outbox import IndexOutboxWorker
    from src.core.knowledge_catalog import KnowledgeCatalog
    from src.core.knowledge_rag_sink import AdvancedRAGCatalogSink
    from src.core.knowledge_recovery import backup_catalog, restore_catalog

    options = dict(collection_name="catalog_restart_" + uuid.uuid4().hex, use_hybrid=True,
                   use_reranking=False, use_parent_context=False)
    if server:
        options["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    catalog = KnowledgeCatalog(tmp_path / "catalog")
    original = pipeline(monkeypatch, tmp_path, **options)
    try:
        sink = AdvancedRAGCatalogSink(catalog, original)
        catalog.put("old.txt", b"committed alpha")
        catalog.put("removed.txt", b"retired")
        assert IndexOutboxWorker(catalog, sink).drain() == 2
        catalog.archive("removed.txt")
        catalog.put("new.txt", b"pending beta")
        backup_catalog(catalog, tmp_path / "snapshot.sqlite3")
        original.vector_store.drop()
    finally:
        original.close_transaction_journal()
        original.vector_store.close()

    restored = restore_catalog(tmp_path / "snapshot.sqlite3", tmp_path / "restored")
    create = QdrantClient.create_collection
    attempts = []
    timeout = TimeoutError("lost create response")

    def interrupt(client, *args, **kwargs):
        attempts.append(kwargs["collection_name"])
        if created:
            create(client, *args, **kwargs)
        raise timeout

    with monkeypatch.context() as patch:
        patch.setattr(QdrantClient, "create_collection", interrupt)
        with pytest.raises(RuntimeError, match="Could not restore vector index") as failed:
            pipeline(patch, tmp_path, **options)
    assert failed.value.__cause__ is timeout
    assert attempts == [options["collection_name"]]
    assert counts(tmp_path) == (0, 0)
    assert restored.pending_index_count() == 2

    # Keep the failed traceback live through a separate, explicit restart.
    with monkeypatch.context() as patch:
        def record(client, *args, **kwargs):
            attempts.append(kwargs["collection_name"])
            return create(client, *args, **kwargs)

        patch.setattr(QdrantClient, "create_collection", record)
        recovered = pipeline(patch, tmp_path, **options)
    try:
        assert len(attempts) == (1 if created else 2)
        assert failed.value.__traceback__ is not None
        sink = AdvancedRAGCatalogSink(restored, recovered)
        assert sink.reconcile()["queued"] == 1
        assert IndexOutboxWorker(restored, sink).drain() == 3
        assert restored.pending_index_count() == 0
        assert recovered.vector_store.count() == recovered.num_chunks == 2
        assert {d.page_content for d in recovered.vector_store.get_all_documents()} == {
            "committed alpha", "pending beta"}
        assert sink.reconcile() == {"queued": 0, "orphan_keys": []}
        assert counts(tmp_path) == (0, 0)
    finally:
        recovered.close_transaction_journal()
        try:
            if server:
                recovered.vector_store.drop()
        finally:
            recovered.vector_store.close()


def test_cannot_replace_live_journal_through_another_path(monkeypatch, tmp_path):
    owner = pipeline(monkeypatch, tmp_path)
    second_path = tmp_path / "another.sqlite3"
    try:
        with pytest.raises(IndexRecoveryRequired, match="already has"):
            IndexJournal(second_path, [owner.vector_store])
        assert owner.vector_store._journal is owner._journal
        assert not second_path.exists()
        owner.add_texts(["committed"])
        assert owner.vector_store.count() == 1
    finally:
        owner.close_transaction_journal()
        owner.vector_store.close()


def test_duplicate_collection_aliases_are_rejected_before_recovery(monkeypatch, tmp_path):
    owner = pipeline(monkeypatch, tmp_path)
    store = owner.vector_store
    try:
        alias = store.sibling(store.config.collection_name)
        with pytest.raises(ValueError, match="distinct"):
            IndexJournal(tmp_path / "another.sqlite3", (s for s in (store, alias)))
        assert alias._journal is None
        assert store._journal is owner._journal
    finally:
        owner.close_transaction_journal()
        store.close()


def test_failed_restore_keeps_primary_error_when_close_fails(monkeypatch, tmp_path):
    primary = TimeoutError("restore")

    def fail(*args, **kwargs):
        raise primary

    def close(*args):
        raise OSError("secondary")

    with monkeypatch.context() as patch:
        patch.setattr("src.rag.advanced_rag.AdvancedRAG._restore_from_vector_store", fail)
        patch.setattr(VectorStoreManager, "close", close)
        with pytest.raises(TimeoutError) as thrown:
            pipeline(monkeypatch, tmp_path)
        assert thrown.value is primary
        if hasattr(primary, "add_note"):
            assert primary.__notes__ == ["Vector store cleanup failed: OSError"]
    reopened = pipeline(monkeypatch, tmp_path)
    reopened.close_transaction_journal()
    reopened.vector_store.close()


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
def test_lost_delete_ack_during_rollback_preserves_all_batches_on_restart(
    monkeypatch, tmp_path, server,
):
    _restart_after_lost_delete(monkeypatch, tmp_path, server, write_failure="after_all")


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
@pytest.mark.parametrize("write_failure", ["before_first", "after_first"])
def test_first_write_timeout_and_lost_rollback_ack_survive_restart(
    monkeypatch, tmp_path, server, write_failure,
):
    _restart_after_lost_delete(monkeypatch, tmp_path, server, write_failure=write_failure)


def _restart_after_lost_delete(monkeypatch, tmp_path, server, *, write_failure):
    partial = write_failure != "after_all"
    options = {"collection_name": "recovery_" + uuid.uuid4().hex}
    if server:
        options["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    rag = pipeline(monkeypatch, tmp_path, **options)
    try:
        with rag._index_transaction():
            rag.vector_store.add_documents([Document(page_content="original")], ids=["0"])
        client = rag.vector_store.store.client
        upsert = client.upsert
        delete = client.delete
        writes, deletes = [], []
        write_error = TimeoutError("lost upsert acknowledgement")
        delete_error = TimeoutError("lost delete acknowledgement")

        def interrupt_first(*args, **kwargs):
            writes.append(len(kwargs["points"]))
            if write_failure == "after_first":
                require_completed(upsert(*args, **kwargs))
            raise write_error

        def lost_ack(*args, **kwargs):
            require_completed(delete(*args, **kwargs))
            deletes.append(True)
            raise delete_error

        with monkeypatch.context() as patch:
            patch.setattr(client, "delete", lost_ack)
            with pytest.raises(IndexRecoveryRequired, match="rollback failed") as failed:
                with rag._index_transaction():
                    # Restore the real upsert before undo needs to put back ID 0.
                    with monkeypatch.context() as writer:
                        if partial:
                            writer.setattr(client, "upsert", interrupt_first)
                        rag.vector_store.add_documents(
                            [Document(page_content=f"replacement {i}") for i in range(260)],
                            ids=[str(i) for i in range(260)],
                        )
                    raise write_error
        # An unrelated transport error must not satisfy either injected failure.
        assert failed.value.__context__ is delete_error
        assert delete_error.__context__ is write_error
        assert deletes == [True]
        assert writes == ([64] if partial else [])
        # Only a started window of 128 IDs has a durable before-image.
        pending = (1, 1) if partial else (1, 3)
        assert counts(tmp_path) == pending
        assert rag.index_recovery_required
        with pytest.raises(IndexRecoveryRequired):
            rag.retrieve("original")
        with pytest.raises(IndexRecoveryRequired):
            rag.add_texts(["should not commit"])
        rag.close_transaction_journal()
        rag.vector_store.close()

        # A second interruption during startup must release the lease and any
        # client created by recovery, without discarding even the last batch.
        with monkeypatch.context() as patch:
            def stop_replay(journal, record):
                with journal.stores[record["store"]].borrow_qdrant_client():
                    raise TimeoutError("offline during startup")

            patch.setattr("src.core.index_transaction.IndexJournal._undo", stop_replay)
            with pytest.raises(TimeoutError, match="offline during startup") as failure:
                pipeline(monkeypatch, tmp_path, **options)
        assert counts(tmp_path) == pending
        rag = pipeline(monkeypatch, tmp_path, **options)
        assert failure.value.__traceback__ is not None
        assert counts(tmp_path) == (0, 0)
        assert not rag.index_recovery_required
        assert rag.num_chunks == rag.vector_store.count() == 1
        assert [doc.page_content for doc in rag.retrieve("original")] == ["original"]
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                rag.vector_store.drop()
        finally:
            rag.vector_store.close()


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
@pytest.mark.parametrize("applied", [False, True])
def test_ingest_timeout_in_second_batch_reverts_partial_writes_across_restart(
    monkeypatch, tmp_path, server, applied,
):
    options = {"collection_name": "partial_" + uuid.uuid4().hex}
    if server:
        options["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    rag = pipeline(monkeypatch, tmp_path, **options)
    try:
        assert rag.add_texts(["original"], [{"source": "kept"}]) == 1
        client = rag.vector_store.store.client
        upsert = client.upsert
        attempted = []
        timeout = TimeoutError("uncertain second batch")

        def interrupt(*args, **kwargs):
            attempted.append(len(kwargs["points"]))
            if len(attempted) != 2:
                return upsert(*args, **kwargs)
            if applied:
                upsert(*args, **kwargs)
            assert client.count(options["collection_name"], exact=True).count == (
                1 + sum(attempted if applied else attempted[:1])
            )
            # Both 64-point writes have the same durable 128-ID before-image.
            # The remaining 132 unattempted IDs are outside this window.
            assert counts(tmp_path) == (1, 1)
            raise timeout

        with monkeypatch.context() as change:
            change.setattr(client, "upsert", interrupt)
            with pytest.raises(TimeoutError) as error:
                rag.add_texts([f"uncommitted {i}" for i in range(260)],
                              [{"source": f"pending-{i}"} for i in range(260)])
        assert error.value is timeout and len(attempted) == 2
        assert 0 < sum(attempted) < 260

        def verify_original():
            assert not rag.index_recovery_required and not rag._journal.active
            assert counts(tmp_path) == (0, 0)
            assert rag.num_chunks == rag.vector_store.count() == 1
            assert [doc.page_content for doc in rag.retrieve("original")] == ["original"]
            assert not rag.retrieve("uncommitted", filter={"source": "pending-0"})

        verify_original()
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag = pipeline(monkeypatch, tmp_path, **options)
        verify_original()
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                rag.vector_store.drop()
        finally:
            rag.vector_store.close()


def test_constructor_failure_does_not_close_borrowed_store(monkeypatch, tmp_path):
    from tests.fakes import fake_embeddings_manager

    owner = VectorStoreManager("qdrant", fake_embeddings_manager(), url=":memory:")
    try:
        owner.add_documents([Document(page_content="keep this")])
        client = owner.store.client
        with monkeypatch.context() as patch:
            def fail(*args, **kwargs):
                raise RuntimeError("borrowed store error")
            patch.setattr("src.rag.advanced_rag.AdvancedRAG._restore_from_vector_store", fail)
            with pytest.raises(RuntimeError, match="borrowed store error"):
                pipeline(monkeypatch, tmp_path, vector_store=owner)
        assert owner.store.client is client
        assert owner.count() == 1
        owner.add_documents([Document(page_content="still usable")])
        assert owner.count() == 2
    finally:
        owner.close()


def _unconfirmed_reply(status):
    from qdrant_client import models

    return None if status is None else models.UpdateResult(status=models.UpdateStatus(status))


@pytest.mark.parametrize("status", ["acknowledged", "wait_timeout", None])
@pytest.mark.parametrize("action", ["embedded", "precomputed", "delete_ids", "delete_filter"])
def test_unconfirmed_point_write_cannot_commit(monkeypatch, tmp_path, action, status):
    rag = pipeline(monkeypatch, tmp_path)
    store = rag.vector_store
    try:
        with rag._index_transaction():
            store.add_documents([Document(page_content="original", metadata={"group": "kept"})], ids=["a"])
        method = "delete" if action.startswith("delete") else "upsert"
        client = store.store.client
        write = getattr(client, method)
        attempts = []

        def uncertain(*args, **kwargs):
            assert kwargs["wait"] is True
            attempts.append(True)
            write(*args, **kwargs)
            return _unconfirmed_reply(status)

        with monkeypatch.context() as fault:
            fault.setattr(client, method, uncertain)
            with pytest.raises(RuntimeError, match="did not confirm"):
                with rag._index_transaction():
                    if action == "delete_ids":
                        store.delete(ids=["a"])
                    elif action == "delete_filter":
                        store.delete(filter={"group": "kept"})
                    else:
                        vectors = [store.embeddings.embed_query("new")] if action == "precomputed" else None
                        store.add_documents([Document(page_content="new")], ids=["b"], vectors=vectors)
        assert attempts == [True] and counts(tmp_path) == (0, 0)
        assert not rag.index_recovery_required
        assert [doc.page_content for doc in store.get_all_documents()] == ["original"]
    finally:
        rag.close_transaction_journal()
        store.close()


@pytest.mark.parametrize("unexpected", [0, 2])
def test_embedding_count_mismatch_rolls_back_preceding_batch(monkeypatch, tmp_path, unexpected):
    rag = pipeline(monkeypatch, tmp_path)
    try:
        assert rag.add_texts(["original"], [{"source": "kept"}]) == 1
        embedder = rag.vector_store.store.embeddings
        embed = embedder.embed_documents
        calls = []

        def wrong_count(texts):
            calls.append(len(texts))
            vectors = embed(texts)
            return vectors if len(calls) == 1 else vectors * unexpected

        with monkeypatch.context() as fault:
            fault.setattr(embedder, "embed_documents", wrong_count)
            with pytest.raises(RuntimeError, match="Embedding count mismatch"):
                rag.add_texts([f"pending {i}" for i in range(65)])
        assert calls == [64, 1]
        assert counts(tmp_path) == (0, 0) and not rag.index_recovery_required
        assert rag.num_chunks == rag.vector_store.count() == 1
        assert [doc.page_content for doc in rag.retrieve("original")] == ["original"]
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("status", ["acknowledged", "wait_timeout", None])
@pytest.mark.parametrize("undo", ["upsert", "delete"])
def test_unconfirmed_undo_preserves_the_journal_until_restart(monkeypatch, tmp_path, undo, status):
    rag = pipeline(monkeypatch, tmp_path)
    try:
        with rag._index_transaction():
            rag.vector_store.add_documents([Document(page_content="original")], ids=["a"])
        attempts = []

        def incomplete(*args, **kwargs):
            assert kwargs["wait"] is True
            attempts.append(True)
            return _unconfirmed_reply(status)

        with monkeypatch.context() as fault:
            with pytest.raises(IndexRecoveryRequired, match="rollback failed"):
                with rag._index_transaction():
                    if undo == "upsert":
                        rag.vector_store.delete(ids=["a"])
                    else:
                        rag.vector_store.add_documents([Document(page_content="pending")], ids=["b"])
                    fault.setattr(rag.vector_store.store.client, undo, incomplete)
                    raise RuntimeError("abort after mutation")
        assert attempts == [True] and counts(tmp_path) == (1, 1)
        assert rag.index_recovery_required
        with pytest.raises(IndexRecoveryRequired):
            rag.retrieve("original")
        with pytest.raises(IndexRecoveryRequired):
            rag.add_texts(["blocked"])
        rag.close_transaction_journal()
        rag.vector_store.close()
        rag = pipeline(monkeypatch, tmp_path)
        assert counts(tmp_path) == (0, 0) and not rag.index_recovery_required
        assert [d.page_content for d in rag.vector_store.get_all_documents()] == ["original"]
    finally:
        rag.close_transaction_journal()
        rag.vector_store.close()


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
def test_wait_timeout_stops_ingest_before_next_batch(monkeypatch, tmp_path, server):
    options = {"collection_name": "wait_" + uuid.uuid4().hex}
    if server:
        options["vector_store_url"] = os.environ["QDRANT_TEST_URL"]
    rag = pipeline(monkeypatch, tmp_path, **options)
    try:
        assert rag.add_texts(["original"], [{"source": "kept"}]) == 1
        client = rag.vector_store.store.client
        write = client.upsert
        batches = []

        def timeout(*args, **kwargs):
            batches.append(len(kwargs["points"]))
            response = write(*args, **kwargs)
            if len(batches) == 2:
                return _unconfirmed_reply("wait_timeout")
            return response

        with monkeypatch.context() as fault:
            fault.setattr(client, "upsert", timeout)
            with pytest.raises(RuntimeError, match="did not confirm"):
                rag.add_texts([f"pending {i}" for i in range(130)])
        assert batches == [64, 64]
        assert not rag.index_recovery_required and counts(tmp_path) == (0, 0)
        assert rag.num_chunks == rag.vector_store.count() == 1
        assert [doc.page_content for doc in rag.retrieve("original")] == ["original"]
    finally:
        rag.close_transaction_journal()
        try:
            if server:
                rag.vector_store.drop()
        finally:
            rag.vector_store.close()
