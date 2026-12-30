"""Coordinate operations across collection managers sharing one Qdrant client."""
import asyncio
from contextlib import contextmanager
from functools import wraps
import os
from threading import BoundedSemaphore, Condition, local
from weakref import WeakSet

from langchain_core.vectorstores import VectorStoreRetriever
from pydantic import PrivateAttr


def require_completed(result):
    """A queued update or wait timeout is insufficient to commit or discard undo records."""
    from qdrant_client.models import UpdateStatus

    if getattr(result, "status", None) != UpdateStatus.COMPLETED:
        raise RuntimeError("Qdrant did not confirm point update completion")


class ClientAccess:
    """Serialize creation, drop and shutdown. Reads can still run concurrently."""

    def __init__(self):
        value = os.environ.get("RAG_QDRANT_MAX_INFLIGHT", "0").strip()
        if not value.isascii() or not value.isdecimal():
            raise ValueError("RAG_QDRANT_MAX_INFLIGHT must be a nonnegative integer")
        self.limit = int(value)
        self.slots = BoundedSemaphore(self.limit) if self.limit else None
        self.gate = Condition()
        self.client = None
        self.open_stores = WeakSet()
        self._active = 0
        self._closing = False
        self._thread = local()

    @contextmanager
    def operation(self, *, search=False):
        if getattr(self._thread, "exclusive", False):
            raise RuntimeError("Cannot start a Qdrant operation during close or drop")
        outer = not getattr(self._thread, "inside", False)
        if outer:
            with self.gate:
                self.gate.wait_for(lambda: not self._closing)
                self._active += 1
            self._thread.inside = True
        try:
            # The outer lease covers queued work. Nested searches on the same
            # thread need exactly one permit, even inside a non-search call.
            if search and self.slots and not getattr(self._thread, "searching", False):
                with self.slots:
                    self._thread.searching = True
                    try:
                        yield
                    finally:
                        self._thread.searching = False
            else:
                yield
        finally:
            if outer:
                self._thread.inside = False
                with self.gate:
                    self._active -= 1
                    if not self._active:
                        self.gate.notify_all()

    @contextmanager
    def exclusive(self):
        if getattr(self._thread, "inside", False) or getattr(self._thread, "exclusive", False):
            raise RuntimeError("Cannot close or drop Qdrant during an active operation")
        with self.gate:
            self.gate.wait_for(lambda: not self._closing)
            self._closing = True
            self._thread.exclusive = True
            try:
                self.gate.wait_for(lambda: not self._active)
                yield
            finally:
                self._closing = False
                self._thread.exclusive = False
                self.gate.notify_all()

    def invalidate(self, name=None):
        """Detach matching aliases while holding exclusive access."""
        for manager in list(self.open_stores):
            if name is None or manager.config.collection_name == name:
                manager._store = None
                self.open_stores.discard(manager)


def managed(*, search=False):
    """Guard public synchronous operations, leaving non-Qdrant stores untouched."""
    def decorate(fn):
        @wraps(fn)
        def call(manager, *args, **kwargs):
            access = manager._client_access
            if access is None:
                return fn(manager, *args, **kwargs)
            with access.operation(search=search):
                return fn(manager, *args, **kwargs)

        return call
    return decorate


class ManagedRetriever(VectorStoreRetriever):
    """Lease the client during LangChain calls, including MMR and async searches."""

    _manager = PrivateAttr()

    @classmethod
    def bind_store(cls, manager, retriever):
        result = cls(vectorstore=retriever.vectorstore, search_type=retriever.search_type,
                     search_kwargs=retriever.search_kwargs, tags=retriever.tags,
                     metadata=retriever.metadata)
        result._manager = manager
        return result

    def _check_store(self):
        # An old pipeline must not recreate a dropped collection on invocation.
        if self._manager._store is not self.vectorstore:
            raise RuntimeError("Qdrant retriever expired after close or drop")

    def _get_relevant_documents(self, query, *, run_manager, **kwargs):
        with self._manager._client_access.operation(search=True):
            self._check_store()
            return super()._get_relevant_documents(query, run_manager=run_manager, **kwargs)

    async def _aget_relevant_documents(self, query, *, run_manager, **kwargs):
        # Ownership follows the worker even if the awaiting task is cancelled.
        return await asyncio.to_thread(self._get_relevant_documents, query,
                                       run_manager=run_manager.get_sync(), **kwargs)

    def add_documents(self, documents, **kwargs):
        with self._manager._client_access.operation():
            self._check_store()
            if self._manager._journal is not None:
                return self._manager.add_documents(documents, **kwargs)
            return super().add_documents(documents, **kwargs)

    async def aadd_documents(self, documents, **kwargs):
        return await asyncio.to_thread(self.add_documents, documents, **kwargs)
