"""Deterministic Qdrant lifecycle races and optional isolated server verification."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier, BoundedSemaphore, Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock
import uuid

import pytest
from langchain_core.documents import Document

from src.core.index_transaction import IndexJournal, IndexRecoveryRequired
from src.core.vector_store import VectorStoreManager
from tests.fakes import fake_embeddings_manager


def family(monkeypatch, ceiling="0"):
    monkeypatch.setenv("RAG_QDRANT_MAX_INFLIGHT", ceiling)
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), url=":memory:")
    child = root.sibling("child")
    leaf = child.sibling("leaf")
    assert leaf._client_owner is child._client_owner is root
    assert leaf._client_access is child._client_access is root._client_access
    return root, child, leaf


@pytest.mark.parametrize("value", ["-1", "1.5", "unlimited", "", "１２"])
def test_invalid_limits_rejected_for_qdrant_only(monkeypatch, value):
    monkeypatch.setenv("RAG_QDRANT_MAX_INFLIGHT", value)
    with pytest.raises(ValueError, match="RAG_QDRANT_MAX_INFLIGHT"):
        VectorStoreManager("qdrant")
    assert VectorStoreManager("faiss")._client_access is None


def test_concurrent_first_access_opens_one_client(monkeypatch):
    root, child, leaf = family(monkeypatch)
    monkeypatch.setenv("RAG_QDRANT_MAX_INFLIGHT", "invalid")
    assert leaf.sibling("later")._client_access.limit == 0
    callers = [root, child, leaf] * 4
    ready = Barrier(len(callers))
    entering, release = Event(), Event()
    created = []

    def build(manager):
        if manager is root:
            entering.set()
            assert release.wait(10)
        result = SimpleNamespace(client=Mock() if manager is root else root.store.client)
        created.append(manager)
        return result

    def open_store(manager):
        ready.wait(timeout=10)
        return manager.store.client

    monkeypatch.setattr(VectorStoreManager, "_create_store", build)
    with ThreadPoolExecutor(len(callers)) as pool:
        jobs = [pool.submit(open_store, m) for m in callers]
        assert entering.wait(10)
        release.set()
        clients = [j.result(timeout=10) for j in jobs]
    assert len(created) == len(set(created)) == 3
    assert all(c is clients[0] for c in clients)
    leaf.close()
    child.close()
    clients[0].close.assert_not_called()
    root.close()
    root.close()
    clients[0].close.assert_called_once_with()


def test_close_waits_for_active_sibling_and_invalidates_all_old_handles(monkeypatch):
    root, child, leaf = family(monkeypatch)
    started, release, closing = Event(), Event(), Event()
    clients = [Mock(), Mock()]
    created = iter(clients)

    def read(*args, **kwargs):
        started.set()
        assert release.wait(10)
        clients[0].close.assert_not_called()
        return ["ok"]

    def build(manager):
        return SimpleNamespace(client=next(created) if manager is root else root.store.client,
                               similarity_search=read)

    def shutdown():
        closing.set()
        root.close()

    monkeypatch.setattr(VectorStoreManager, "_create_store", build)
    assert child.store.client is clients[0]
    with ThreadPoolExecutor(2) as pool:
        query = pool.submit(leaf.similarity_search, "sample")
        assert started.wait(10)
        end = pool.submit(shutdown)
        try:
            assert closing.wait(10)
            with root._client_access.gate:
                assert root._client_access.gate.wait_for(lambda: root._client_access._closing, timeout=3)
            assert not end.done()
            clients[0].close.assert_not_called()
        finally:
            release.set()
        assert query.result(timeout=10) == ["ok"]
        end.result(timeout=10)
    clients[0].close.assert_called_once_with()
    assert child.store.client is leaf.store.client is root.store.client is clients[1]
    root.close()
    clients[1].close.assert_called_once_with()


@pytest.mark.parametrize("limit,parallel", [(0, 8), (2, 2), (1, 1)])
def test_search_limit_spans_collections_and_both_interfaces(monkeypatch, limit, parallel):
    root, child, leaf = family(monkeypatch, str(limit))
    callers = [root, child, leaf, child] * 2
    ready, working = Barrier(len(callers)), Barrier(parallel)
    lock = Lock()
    active = peak = count = 0

    def read(*args, **kwargs):
        nonlocal active, peak, count
        with lock:
            active += 1
            count += 1
            peak = max(peak, active)
        try:
            working.wait(timeout=10)
            return ["ok"]
        finally:
            with lock:
                active -= 1

    def query(i):
        m = callers[i]
        ready.wait(timeout=10)
        return (m.similarity_search if i % 2 else m.similarity_search_with_score)("q")

    backend = SimpleNamespace(client=Mock(), similarity_search=read, similarity_search_with_score=read)
    monkeypatch.setattr(VectorStoreManager, "_create_store", lambda _: backend)
    with ThreadPoolExecutor(len(callers)) as pool:
        assert list(pool.map(query, range(len(callers)))) == [["ok"]] * len(callers)
    assert (peak, count, active) == (parallel, len(callers), 0)
    root.close()


def test_search_error_propagates_once_and_returns_permit(monkeypatch):
    root, child, _ = family(monkeypatch, "1")
    backend = Mock()
    backend.similarity_search.side_effect = TimeoutError("unavailable")
    backend.similarity_search_with_score.return_value = []
    monkeypatch.setattr(VectorStoreManager, "_create_store", lambda _: backend)
    with pytest.raises(TimeoutError):
        root.similarity_search("q")
    backend.similarity_search.assert_called_once()
    assert root._client_access._active == 0
    assert root._client_access.slots.acquire(blocking=False)
    root._client_access.slots.release()
    assert child.similarity_search_with_score("new") == []
    root.close()


def test_reentrant_close_rejected_and_exception_does_not_stick(monkeypatch):
    root, child, _ = family(monkeypatch, "1")
    with root._client_access.operation(search=True):
        with child._client_access.operation():
            with pytest.raises(RuntimeError, match="active"):
                root.close()
    root.close()


def test_initialization_failure_closes_owned_client_only(monkeypatch):
    pytest.importorskip("langchain_qdrant")
    root, child, _ = family(monkeypatch)
    client = Mock()
    client.collection_exists.side_effect = TimeoutError("original")
    client.close.side_effect = RuntimeError("cleanup")
    monkeypatch.setattr(root, "_qdrant_client", lambda: client)
    with pytest.raises(TimeoutError, match="original"):
        root.count()
    assert root._store is None
    client.close.assert_called_once()
    client.reset_mock()
    monkeypatch.setattr(child, "_qdrant_client", lambda: client)
    with pytest.raises(TimeoutError, match="original"):
        child.count()
    client.close.assert_not_called()


@pytest.mark.parametrize("created", [True, False])
@pytest.mark.parametrize("reply", [False, None])
def test_unconfirmed_create_never_publishes_a_store_or_retries(monkeypatch, created, reply):
    root, child, _ = family(monkeypatch)
    try:
        root.add_documents([Document(page_content="kept")])
        client = root.store.client
        create = client.create_collection
        attempts = []

        def unconfirmed(*args, **kwargs):
            attempts.append(kwargs["collection_name"])
            if created:
                assert create(*args, **kwargs)
            return reply

        with monkeypatch.context() as fault:
            fault.setattr(client, "create_collection", unconfirmed)
            with pytest.raises(RuntimeError, match="did not confirm collection creation"):
                child.count()
        assert attempts == ["child"] and child._store is None
        assert root.store.client is client and root.count() == 1
        assert client.collection_exists("child") is created
        assert child.count() == 0
    finally:
        root.close()


def test_embedded_drop_releases_owner_and_preserves_sibling(tmp_path, monkeypatch):
    pytest.importorskip("langchain_qdrant")
    monkeypatch.setenv("RAG_QDRANT_MAX_INFLIGHT", "2")
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    sibling = root.sibling("books")
    try:
        sibling.add_documents([Document(page_content="a")], ids=["1"])
        first = root.store.client
        root.drop()
        assert sibling.count() == 1
        assert sibling.store.client is root.store.client and first is not root.store.client
        sibling.drop()
        assert "books" not in root.collection_names()
        assert root.count() == 0
    finally:
        root.close()


@pytest.mark.parametrize("sibling", [False, True])
def test_recreating_embedded_collection_never_resurrects_points(tmp_path, sibling):
    pytest.importorskip("langchain_qdrant")
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    other = root.sibling("other")
    victim, survivor = (other, root) if sibling else (root, other)
    try:
        victim.add_documents([Document(page_content="removed")])
        survivor.add_documents([Document(page_content="kept")])
        old = victim.get_retriever()
        # Keep a reference alive so success cannot depend on GC timing.
        collection = root.store.client._client.collections[victim.config.collection_name]
        victim.drop()
        assert not (tmp_path / "collection" / victim.config.collection_name).exists()
        with pytest.raises(RuntimeError, match="expired"):
            old.invoke("removed")
        assert collection is not None
        assert victim.count() == 0
        assert [doc.page_content for doc in survivor.get_all_documents()] == ["kept"]
        root.close()
        assert victim.get_all_documents() == []
        assert survivor.count() == 1
    finally:
        root.close()


def test_incomplete_embedded_drop_blocks_reopening_stale_storage(tmp_path, monkeypatch):
    pytest.importorskip("langchain_qdrant")
    from qdrant_client.local import qdrant_local

    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    child = root.sibling("private")
    try:
        root.add_documents([Document(page_content="kept")])
        child.add_documents([Document(page_content="removed")])
        old = child.get_retriever()
        # Simulate the pinned client's best-effort filesystem cleanup failing.
        with monkeypatch.context() as patch:
            patch.setattr(qdrant_local, "shutil", SimpleNamespace(rmtree=lambda *a, **k: None))
            with pytest.raises(RuntimeError, match="Unregistered"):
                child.drop()
        with pytest.raises(RuntimeError, match="expired"):
            old.invoke("removed")
        assert "private" not in root.collection_names()
        assert root.count() == 1
        with pytest.raises(RuntimeError, match="Unregistered"):
            child.count()
        root.close()
        with pytest.raises(RuntimeError, match="Unregistered"):
            root.sibling("private").add_documents([Document(page_content="new")])
        assert "private" not in root.collection_names()
        assert root.count() == 1
    finally:
        root.close()


def test_failed_embedded_delete_discards_closed_handles(tmp_path, monkeypatch):
    pytest.importorskip("langchain_qdrant")
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    child = root.sibling("child")
    try:
        root.add_documents([Document(page_content="kept")])
        child.add_documents([Document(page_content="original")])
        old = child.get_retriever()
        client = root.store.client
        failure = OSError("metadata unavailable")
        delete = Mock(side_effect=failure)
        monkeypatch.setattr(client, "delete_collection", delete)
        with pytest.raises(OSError) as error:
            child.drop()
        assert error.value is failure
        delete.assert_called_once_with("child")
        assert child._store is root._store is None
        with pytest.raises(RuntimeError, match="expired"):
            old.invoke("original")
        assert root.count() == 1
        assert root.store.client is not client
        assert [doc.page_content for doc in child.get_all_documents()] == ["original"]
        child.add_documents([Document(page_content="new")])
        assert child.count() == 2
    finally:
        root.close()


def test_unconfirmed_embedded_delete_reopens_storage_without_losing_data(tmp_path, monkeypatch):
    pytest.importorskip("langchain_qdrant")
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    try:
        root.add_documents([Document(page_content="kept")])
        client = root.store.client
        old = root.get_retriever()
        delete = Mock(return_value=False)
        monkeypatch.setattr(client, "delete_collection", delete)
        with pytest.raises(RuntimeError, match="confirm"):
            root.drop()
        delete.assert_called_once_with(root.config.collection_name)
        with pytest.raises(RuntimeError, match="expired"):
            old.invoke("kept")
        assert root.store.client is not client
        assert [d.page_content for d in root.get_all_documents()] == ["kept"]
    finally:
        root.close()


def test_failed_existence_check_leaves_live_handles_untouched(monkeypatch):
    root, child, _ = family(monkeypatch)
    try:
        child.add_documents([Document(page_content="kept")])
        live = child.get_retriever()
        client = root.store.client
        failure = TimeoutError("preflight")
        delete = Mock()
        with monkeypatch.context() as change:
            change.setattr(client, "collection_exists", Mock(side_effect=failure))
            change.setattr(client, "delete_collection", delete)
            with pytest.raises(TimeoutError) as exc:
                child.drop()
            assert exc.value is failure
            delete.assert_not_called()
        assert live.invoke("kept")[0].page_content == "kept"
        assert child.store.client is client
    finally:
        root.close()


def test_embedded_drop_by_qdrant_alias_does_not_close_target(tmp_path):
    pytest.importorskip("langchain_qdrant")
    from qdrant_client import models

    root = VectorStoreManager("qdrant", fake_embeddings_manager(), persist_directory=str(tmp_path))
    try:
        root.add_documents([Document(page_content="kept")])
        root.store.client.update_collection_aliases([
            models.CreateAliasOperation(create_alias=models.CreateAlias(
                collection_name=root.config.collection_name, alias_name="alias",
            ))
        ])
        with pytest.raises(ValueError, match="alias"):
            root.sibling("alias").drop()
        root.add_documents([Document(page_content="new")])
        assert root.count() == 2
        root.close()
        assert root.count() == 2
    finally:
        root.close()


def test_drop_only_invalidates_aliases_of_named_memory_collection(monkeypatch):
    root, child, leaf = family(monkeypatch)
    alias = leaf.sibling("child")
    try:
        root.add_documents([Document(page_content="root")])
        child.add_documents([Document(page_content="retained")])
        assert alias.count() == 1
        first = root.store.client
        root.drop()
        assert child.collection_names() == ["child"]
        assert alias.count() == child.count() == 1
        assert root.count() == 0 and root.store.client is first
        alias.drop()
        assert child._store is alias._store is None
        assert child.count() == 0
        assert root.store.client is first
    finally:
        root.close()


@pytest.mark.parametrize("server", [
    False, pytest.param(True, marks=pytest.mark.skipif(
        not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")),
])
@pytest.mark.parametrize("drop_owner", [False, True])
@pytest.mark.parametrize("outcome", ["before", "after", "negative"])
def test_uncertain_drop_expires_old_retrievers_and_keeps_other_collections(
    monkeypatch, server, drop_owner, outcome,
):
    name = "drop_" + uuid.uuid4().hex
    url = os.environ["QDRANT_TEST_URL"] if server else ":memory:"
    owner = VectorStoreManager("qdrant", fake_embeddings_manager(), collection_name=name, url=url)
    sibling = owner.sibling(name + "_child")
    target, survivor = (owner, sibling) if drop_owner else (sibling, owner)
    key = target.config.collection_name
    alias = survivor.sibling(key)
    try:
        target.add_documents([Document(page_content="previous")])
        survivor.add_documents([Document(page_content="kept")])
        old = target.get_retriever()
        old_alias = alias.get_retriever()
        other = survivor.get_retriever()
        client = owner.store.client
        delete = client.delete_collection
        timeout = TimeoutError("lost delete acknowledgement")

        def interrupt(collection):
            if outcome == "negative":
                return False
            if outcome == "after":
                assert delete(collection)
            raise timeout

        with monkeypatch.context() as change:
            attempted = Mock(side_effect=interrupt)
            change.setattr(client, "delete_collection", attempted)
            if outcome == "negative":
                with pytest.raises(RuntimeError, match="confirm"):
                    target.drop()
            else:
                with pytest.raises(TimeoutError) as failure:
                    target.drop()
                assert failure.value is timeout
            attempted.assert_called_once_with(key)

        assert client.collection_exists(key) == (outcome != "after")
        # Reuse exactly the same name before invoking either old handle.
        current = survivor.sibling(key)
        if outcome == "after":
            current.add_documents([Document(page_content="replacement")])
        expected = "replacement" if outcome == "after" else "previous"
        for retriever in (old, old_alias):
            with pytest.raises(RuntimeError, match="expired"):
                retriever.invoke(expected)
            with pytest.raises(RuntimeError, match="expired"):
                asyncio.run(retriever.aadd_documents([Document(page_content="stale")]))
        assert [d.page_content for d in target.get_all_documents()] == [expected]
        assert alias.count() == current.count() == 1
        assert other.invoke("kept")[0].page_content == "kept"
        assert survivor.store.client is client
    finally:
        try:
            if server:
                sibling.drop()
                owner.drop()
        finally:
            owner.close()


def test_nested_search_takes_one_permit_and_exclusive_reentry_fails(monkeypatch):
    root, child, _ = family(monkeypatch, "1")
    access = root._client_access
    with access.operation():
        with access.operation(search=True), child._client_access.operation(search=True):
            assert access._active == 1
            assert not access.slots.acquire(blocking=False)
        assert access.slots.acquire(blocking=False)
        access.slots.release()
    with access.exclusive():
        with pytest.raises(RuntimeError, match="active"):
            root.close()
        with pytest.raises(RuntimeError, match="during close"):
            child.count()
    assert access._active == 0 and not access._closing


def test_failed_close_detaches_every_handle_once(monkeypatch):
    root, child, leaf = family(monkeypatch)
    client = Mock()
    client.close.side_effect = TimeoutError("close failure")
    monkeypatch.setattr(VectorStoreManager, "_create_store", lambda _: SimpleNamespace(client=client))
    assert child.store.client is root.store.client is leaf.store.client
    with pytest.raises(TimeoutError, match="close failure"):
        root.close()
    assert root._store is child._store is leaf._store is root._client_access.client is None
    root.close()
    client.close.assert_called_once()


def test_close_drains_both_queued_and_running_searches(monkeypatch):
    root, child, leaf = family(monkeypatch, "1")
    access = root._client_access
    started, release, queued = Event(), Event(), Event()
    backend = Mock()
    calls = []

    def read(query, **kwargs):
        calls.append(query)
        started.set()
        assert release.wait(10)
        backend.client.close.assert_not_called()
        return []

    class TrackedSemaphore(BoundedSemaphore):
        def __enter__(self):
            if started.is_set():
                queued.set()
            return super().__enter__()

    monkeypatch.setattr(access, "slots", TrackedSemaphore(1))
    monkeypatch.setattr(VectorStoreManager, "_create_store", lambda _: backend)
    backend.similarity_search.side_effect = read
    assert root.store is backend
    with ThreadPoolExecutor(3) as pool:
        first = pool.submit(child.similarity_search, "first")
        assert started.wait(10)
        second = pool.submit(leaf.similarity_search, "second")
        try:
            assert queued.wait(10)
            close = pool.submit(root.close)
            with access.gate:
                assert access.gate.wait_for(lambda: access._closing, timeout=3)
                assert access._active == 2
            assert not close.done() and calls == ["first"]
        finally:
            release.set()
        assert first.result(timeout=10) == second.result(timeout=10) == []
        close.result(timeout=10)
    assert calls == ["first", "second"]
    backend.client.close.assert_called_once()


@pytest.mark.parametrize("search", ["similarity", "mmr", "similarity_score_threshold"])
def test_langchain_retriever_uses_guard_and_expires_on_drop(monkeypatch, search):
    root, child, leaf = family(monkeypatch, "1")
    try:
        options = {"score_threshold": 0.0} if search == "similarity_score_threshold" else {}
        retriever = child.get_retriever(search, k=1, **options)
        retriever.add_documents([Document(page_content="hello")])
        access = root._client_access
        method = {"mmr": "max_marginal_relevance_search",
                  "similarity": "similarity_search",
                  "similarity_score_threshold": "similarity_search_with_relevance_scores"}[search]
        original = getattr(child.store, method)

        def guarded(*args, **kwargs):
            assert access._active == 1
            assert not access.slots.acquire(blocking=False)
            return original(*args, **kwargs)

        monkeypatch.setattr(child.store, method, guarded)
        assert retriever.invoke("hello")[0].page_content == "hello"
        assert asyncio.run(retriever.ainvoke("hello"))[0].page_content == "hello"
        assert access._active == 0
        leaf.sibling("child").drop()
        with pytest.raises(RuntimeError, match="expired"):
            retriever.invoke("hello")
        with pytest.raises(RuntimeError, match="expired"):
            asyncio.run(retriever.aadd_documents([Document(page_content="stale")]))
        assert "child" not in root.collection_names()
    finally:
        root.close()


def test_journal_capture_and_undo_hold_the_same_client(monkeypatch, tmp_path):
    root, child, _ = family(monkeypatch)
    journal = IndexJournal(tmp_path / "undo.sqlite3", [child])
    try:
        retriever = child.get_retriever()
        client = child.store.client
        with pytest.raises(IndexRecoveryRequired, match="outside"):
            retriever.add_documents([Document(page_content="no transaction")])
        journal.begin()
        retriever.add_documents([Document(page_content="committed")], ids=["one"])
        journal.commit()
        assert child.count() == 1
        calls = []

        def instrument(name):
            original = getattr(client, name)

            def wrapped(*args, **kwargs):
                assert root._client_access._active == 1
                with pytest.raises(RuntimeError, match="active"):
                    root.close()
                calls.append(name)
                return original(*args, **kwargs)
            monkeypatch.setattr(client, name, wrapped)

        for name in ("retrieve", "upsert", "delete"):
            instrument(name)
        journal.begin()
        child.add_documents([Document(page_content="change"), Document(page_content="extra")],
                            ids=["one", "two"])
        assert journal.recover()
        assert calls == ["retrieve", "upsert", "upsert", "delete"]
        assert [d.page_content for d in child.get_all_documents()] == ["committed"]
    finally:
        journal.close()
        root.close()


def test_async_cancel_still_drains_worker_before_close(monkeypatch):
    root, child, _ = family(monkeypatch, "1")
    started, release, completed = Event(), Event(), Event()
    retriever = child.get_retriever()
    access = root._client_access

    def read(*args, **kwargs):
        started.set()
        assert release.wait(10)
        assert child._store is not None
        completed.set()
        return []

    def closing():
        with access.gate:
            return access.gate.wait_for(lambda: access._closing, timeout=3)

    async def run():
        task = asyncio.create_task(retriever.ainvoke("cancellable"))
        try:
            assert await asyncio.to_thread(started.wait, 10)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            stop = asyncio.create_task(asyncio.to_thread(root.close))
            assert await asyncio.to_thread(closing)
            assert not stop.done() and access._active == 1
        finally:
            release.set()
        await asyncio.wait_for(stop, timeout=10)

    monkeypatch.setattr(child.store, "similarity_search", read)
    try:
        asyncio.run(run())
        assert completed.is_set() and access._active == 0
        assert child._store is root._store is None
    finally:
        release.set()
        root.close()


@pytest.mark.skipif(not os.getenv("QDRANT_TEST_URL"), reason="requires isolated Qdrant service")
def test_server_close_during_sibling_query_and_reopen(monkeypatch):
    name = "owner_" + uuid.uuid4().hex
    root = VectorStoreManager("qdrant", fake_embeddings_manager(), collection_name=name,
                              url=os.environ["QDRANT_TEST_URL"])
    child = root.sibling(name + "_child")
    ready, release = Event(), Event()
    try:
        child.add_documents([Document(page_content="kept", metadata={"group": 1})], ids=["doc"])
        original = child.store.client
        request = original.query_points

        def query(*args, **kwargs):
            ready.set()
            assert release.wait(10)
            return request(*args, **kwargs)

        monkeypatch.setattr(original, "query_points", query)
        with ThreadPoolExecutor(2) as pool:
            read = pool.submit(child.similarity_search, "kept", filter={"group": 1})
            try:
                assert ready.wait(10)
                close = pool.submit(root.close)
                with root._client_access.gate:
                    assert root._client_access.gate.wait_for(lambda: root._client_access._closing, timeout=3)
                assert not close.done()
            finally:
                release.set()
            assert [d.page_content for d in read.result(timeout=10)] == ["kept"]
            close.result(timeout=10)
        assert child.count() == 1 and root.count() == 0
        assert child.store.client is root.store.client is not original
    finally:
        release.set()
        try:
            child.drop()
            root.drop()
        finally:
            root.close()
