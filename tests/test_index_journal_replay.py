"""Replay must depend on the original collections, never on a new empty index."""
from contextlib import closing
import os
import uuid

from langchain_core.documents import Document
import pytest

from src.core.index_transaction import IndexJournal, IndexRecoveryRequired
from src.core.vector_store import VectorStoreManager
from tests.fakes import fake_embeddings_manager
from tests.test_index_recovery_restart import counts


def interrupt_rollback(monkeypatch, journal):
    def disconnected(record):
        raise TimeoutError("unavailable during undo")

    with monkeypatch.context() as patch:
        patch.setattr(journal, "_undo", disconnected)
        with pytest.raises(TimeoutError, match="unavailable during undo"):
            journal.recover()
    assert journal.blocked and not journal.active


@pytest.mark.parametrize("server", [
    False,
    pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
@pytest.mark.parametrize("missing_owner", [True, False])
def test_missing_collection_stops_replay_before_any_write(monkeypatch, tmp_path, server, missing_owner):
    """Undo cannot reconstruct untouched points from a missing collection."""
    name = "replay_" + uuid.uuid4().hex
    owner = VectorStoreManager("qdrant", fake_embeddings_manager(), collection_name=name,
                               url=os.getenv("QDRANT_TEST_URL") if server else None,
                               persist_directory=str(tmp_path / "store"))
    child = owner.sibling(name + "_child")
    first, second = (owner, child) if missing_owner else (child, owner)
    path = tmp_path / "undo.sqlite3"
    manifest = tmp_path / "manifest.json"
    manifest.write_bytes(b"original")
    try:
        first.add_documents([Document(page_content="unrelated"), Document(page_content="before")],
                            ids=["kept", "changed"])
        second.add_documents([Document(page_content="other")], ids=["second"])
        backup, offset = first.store.client.scroll(first.config.collection_name,
                                                   with_payload=True, with_vectors=True)
        assert offset is None and len(backup) == 2
        with closing(IndexJournal(path, [owner, child])) as journal:
            journal.begin()
            first.add_documents([Document(page_content="pending")], ids=["changed"])
            second.add_documents([Document(page_content="pending")], ids=["second"])
            journal.before_manifest(manifest)
            manifest.write_bytes(b"pending")
            interrupt_rollback(monkeypatch, journal)
        assert counts(tmp_path) == (1, 3)
        first.drop()
        owner.close()

        with pytest.raises(IndexRecoveryRequired, match="missing collection"):
            with closing(IndexJournal(path, [owner, child])):
                pass
        assert counts(tmp_path) == (1, 3)
        assert manifest.read_bytes() == b"pending"
        assert first.config.collection_name not in owner.collection_names()
        assert [d.page_content for d in second.get_all_documents()] == ["pending"]

        # Simulate restoring the entire lost collection before restarting.
        from qdrant_client import models

        client = first.store.client
        client.upsert(first.config.collection_name, [
            models.PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in backup
        ], wait=True)
        owner.close()
        with closing(IndexJournal(path, [owner, child])) as recovered:
            assert not recovered.blocked and counts(tmp_path) == (0, 0)
            assert manifest.read_bytes() == b"original"
            assert {d.page_content for d in first.get_all_documents()} == {"before", "unrelated"}
            assert [d.page_content for d in second.get_all_documents()] == ["other"]
    finally:
        try:
            if server:
                child.drop()
                owner.drop()
        finally:
            owner.close()


def test_replaying_child_never_creates_unrelated_owner_or_calls_embedder(monkeypatch, tmp_path):
    owner = VectorStoreManager("qdrant", fake_embeddings_manager(), collection_name="unused",
                               persist_directory=str(tmp_path / "store"))
    child = owner.sibling("target")
    path = tmp_path / "undo.sqlite3"
    try:
        child.add_documents([Document(page_content="original")], ids=["a"])
        with closing(IndexJournal(path, [child])) as journal:
            journal.begin()
            child.delete(ids=["a"])
            interrupt_rollback(monkeypatch, journal)
        owner.drop()
        owner.close()

        with monkeypatch.context() as patch:
            def unavailable(*args, **kwargs):
                pytest.fail("Replay must not invoke embedding or create a collection")

            patch.setattr(owner.embeddings.embeddings, "embed_query", unavailable)
            patch.setattr(owner.embeddings.embeddings, "embed_documents", unavailable)
            with closing(IndexJournal(path, [child])) as recovered:
                assert not recovered.blocked and counts(tmp_path) == (0, 0)
                assert owner.collection_names() == ["target"]
        assert [d.page_content for d in child.get_all_documents()] == ["original"]
    finally:
        owner.close()


@pytest.mark.parametrize("lost_response", [False, True])
def test_replay_checks_each_target_once_and_preserves_uncertain_journal(monkeypatch, tmp_path, lost_response):
    owner = VectorStoreManager("qdrant", fake_embeddings_manager(), url=":memory:")
    path = tmp_path / "undo.sqlite3"
    try:
        with closing(IndexJournal(path, [owner])) as journal:
            journal.begin()
            for i in range(3):
                owner.add_documents([Document(page_content=str(i))], ids=["same"])
            client = owner.store.client
            checks = []
            error = TimeoutError("collection check")

            def uncertain(name):
                checks.append(name)
                if lost_response:
                    raise error
                return None

            with monkeypatch.context() as patch:
                patch.setattr(client, "collection_exists", uncertain)
                with pytest.raises(TimeoutError if lost_response else IndexRecoveryRequired) as failed:
                    journal.recover()
                if lost_response:
                    assert failed.value is error
            assert checks == ["default"] and journal.blocked and counts(tmp_path) == (1, 3)
            assert [d.page_content for d in owner.get_all_documents()] == ["2"]
            with monkeypatch.context() as patch:
                exists = client.collection_exists

                def observed(name):
                    checks.append(name)
                    return exists(name)

                patch.setattr(client, "collection_exists", observed)
                assert journal.recover()
            assert checks == ["default", "default"] and not journal.blocked
            assert counts(tmp_path) == (0, 0) and owner.count() == 0
    finally:
        owner.close()


def test_listing_and_dropping_absent_collections_do_not_create_them(monkeypatch):
    from qdrant_client import QdrantClient

    def unexpected(*args, **kwargs):
        pytest.fail("Administrative operation created a collection")

    monkeypatch.setattr(QdrantClient, "create_collection", unexpected)
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), url=":memory:")
    child = root.sibling("child")
    try:
        assert child.collection_names() == []
        root.close()
        child.drop()
        root.drop()
        assert root.collection_names() == []
        assert root._store is child._store is None
    finally:
        root.close()
