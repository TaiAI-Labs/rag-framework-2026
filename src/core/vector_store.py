"""
Vector Store Manager
===================

Abstraction layer for vector databases supporting multiple backends.

Supported backends:
- FAISS (local; saved to ``persist_directory`` when one is given)
- ChromaDB (persistent, local)
- Qdrant (production): a server (``url``), an embedded on-disk store
  (``persist_directory``) or an in-memory store (``url=":memory:"``)

Usage:
    # FAISS (in-memory)
    store = VectorStoreManager(provider="faiss", embeddings=embeddings)

    # Qdrant without a server, kept on disk
    store = VectorStoreManager(provider="qdrant", embeddings=embeddings,
                               persist_directory="./qdrant_data")

    # Add documents
    store.add_documents(documents, ids=chunk_ids)

    # Search
    results = store.similarity_search("query", k=5, filter={"source_root": "..."})
"""

import logging
import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field

from langchain_core.documents import Document

from src.core.qdrant_access import ClientAccess, ManagedRetriever, managed, require_completed

logger = logging.getLogger(__name__)

# Namespace for mapping arbitrary document ids to the UUIDs Qdrant requires.
QDRANT_ID_NAMESPACE = uuid.UUID("6f1d3c1e-7a51-4c55-9b0a-2f4d1b9e8c11")


def qdrant_point_id(doc_id: Any):
    """Qdrant accepts only UUIDs and unsigned ints; map other ids to a stable UUID."""
    if isinstance(doc_id, bool) or not isinstance(doc_id, (str, int, uuid.UUID)):
        raise ValueError("Expected a string, UUID or integer document ID")
    if isinstance(doc_id, int) and doc_id >= 0:
        if doc_id >= 2 ** 64:
            raise ValueError("Qdrant integer point IDs must fit uint64")
        return doc_id
    text = str(doc_id)
    try:
        return str(uuid.UUID(text))
    except ValueError:
        return str(uuid.uuid5(QDRANT_ID_NAMESPACE, text))


def delete_qdrant_collection(client, name: str) -> None:
    """Require the single collection delete request to be acknowledged."""
    if client.delete_collection(name) is not True:
        raise RuntimeError("Qdrant did not confirm collection deletion")


def _validate_dense_vectors(vectors, dimension=None):
    """Check the entire input before replacing IDs or sending the first batch."""
    import numpy as np

    with np.errstate(over="ignore", invalid="ignore"):
        for vector in vectors:
            row = np.asarray(vector)
            if row.ndim != 1 or not row.size or row.dtype.kind not in "iuf":
                raise ValueError("Expected a nonempty, one-dimensional numeric vector")
            # NumPy promotes a bool in a mixed Python sequence to a number.
            # The original sequence still goes to the strict Qdrant client.
            if not isinstance(vector, np.ndarray) and any(isinstance(v, (bool, np.bool_)) for v in vector):
                raise ValueError("Boolean values are not vector components")
            if dimension is None:
                dimension = row.size
            if row.size != dimension:
                raise ValueError(f"Expected vector dimension {dimension}, received {row.size}")
            if not np.isfinite(row.astype(np.float32, copy=False)).all():
                raise ValueError("Expected finite float32 vector components")
    return dimension


def metadata_matches(metadata: Dict[str, Any], filter: Dict[str, Any]) -> bool:
    """Equality filter on metadata; a list value matches any of its items."""
    metadata = metadata or {}
    for key, expected in filter.items():
        value = metadata.get(key)
        if isinstance(expected, (list, tuple, set)):
            if value not in expected:
                return False
        elif value != expected:
            return False
    return True


@dataclass
class VectorStoreConfig:
    """Configuration for vector store."""
    provider: str = "faiss"
    collection_name: str = "default"
    persist_directory: Optional[str] = None
    url: Optional[str] = None
    api_key: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)


class VectorStoreManager:
    """
    Vector store manager with multi-backend support.

    Provides a unified interface for different vector databases. Metadata
    filters are plain dicts (``{"source_root": "/docs"}``) for every backend.

    Example:
        from src.core import EmbeddingsManager, VectorStoreManager

        # Create embeddings
        embeddings = EmbeddingsManager(provider="huggingface")

        # Create vector store
        store = VectorStoreManager(
            provider="qdrant",
            embeddings=embeddings,
            persist_directory="./qdrant_data"
        )

        # Add documents
        store.add_documents(documents)

        # Search
        results = store.similarity_search("What is Python?", k=5)
    """

    def __init__(
        self,
        provider: str = "faiss",
        embeddings=None,
        collection_name: str = "default",
        persist_directory: Optional[str] = None,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        *,
        _client_owner: Optional["VectorStoreManager"] = None,
    ):
        """
        Initialize vector store manager.

        Args:
            provider: Vector store backend ('faiss', 'chroma', 'qdrant')
            embeddings: Embeddings instance
            collection_name: Name of the collection/index
            persist_directory: Directory for persistent storage (Qdrant: embedded
                on-disk mode when no url is given)
            url: URL for remote vector stores (Qdrant: ":memory:" for in-memory)
            api_key: API key for remote vector stores
        """
        self.config = VectorStoreConfig(
            provider=provider,
            collection_name=collection_name,
            persist_directory=persist_directory,
            url=url,
            api_key=api_key,
        )

        self.embeddings = embeddings
        self._store = None
        self._client_owner = _client_owner
        self._client_access = None
        if provider == "qdrant":
            self._client_access = _client_owner._client_access if _client_owner else ClientAccess()
        self._journal = None

    def sibling(self, collection_name: str) -> "VectorStoreManager":
        """
        Another collection on the same backend and location.

        Qdrant siblings share this manager's client: an embedded store can be
        opened by one client only. FAISS siblings are separate index files in
        the same directory.
        """
        owner = (self._client_owner or self) if self.config.provider == "qdrant" else None
        return VectorStoreManager(
            provider=self.config.provider,
            embeddings=self.embeddings,
            collection_name=collection_name,
            persist_directory=self.config.persist_directory,
            url=self.config.url,
            api_key=self.config.api_key,
            _client_owner=owner,
        )

    @property
    def store(self):
        """Get or create the backend. Raw handles must not outlive the owning client."""
        access = self._client_access
        if access is not None:
            with access.gate:
                if self._store is None:
                    self._store = self._create_store()
                    if self._client_owner is None:
                        access.client = self._store.client
                    access.open_stores.add(self)
                return self._store
        if self._store is None:
            self._store = self._create_store()
        return self._store

    def _create_store(self):
        """Create vector store instance based on provider."""
        if self.config.provider == "faiss":
            return self._create_faiss_store()
        elif self.config.provider == "chroma":
            return self._create_chroma_store()
        elif self.config.provider == "qdrant":
            return self._create_qdrant_store()
        else:
            raise ValueError(f"Unknown provider: {self.config.provider}")

    def _faiss_index_file(self) -> Optional[Path]:
        if not self.config.persist_directory:
            return None
        return Path(self.config.persist_directory) / f"{self.config.collection_name}.faiss"

    def _create_faiss_store(self):
        """Load a saved FAISS index, or return None until documents are added."""
        try:
            from langchain_community.vectorstores import FAISS
        except ImportError:
            raise ImportError(
                "faiss-cpu is required for FAISS. "
                "Install it with: pip install faiss-cpu"
            )

        index_file = self._faiss_index_file()
        if index_file is None or not index_file.is_file():
            return None

        # FAISS loads pickle data. Production API uses Qdrant; local callers
        # must explicitly trust their persistent index before loading it.
        import os
        if os.getenv("RAG_TRUST_FAISS_INDEX", "").lower() not in {"1", "true", "yes"}:
            raise ValueError("FAISS index loading requires RAG_TRUST_FAISS_INDEX=true")
        return FAISS.load_local(
            self.config.persist_directory,
            self.embeddings.embeddings,
            index_name=self.config.collection_name,
            allow_dangerous_deserialization=True,
        )

    def _create_chroma_store(self):
        """Create ChromaDB vector store."""
        try:
            from langchain_community.vectorstores import Chroma
        except ImportError:
            raise ImportError(
                "chromadb is required for Chroma. "
                "Install it with: pip install chromadb"
            )

        return Chroma(
            collection_name=self.config.collection_name,
            embedding_function=self.embeddings.embeddings,
            persist_directory=self.config.persist_directory,
        )

    def _qdrant_client(self):
        """Client for the configured Qdrant mode: memory, server or embedded on disk."""
        from qdrant_client import QdrantClient

        if self._client_access.client is not None:
            return self._client_access.client
        if self._client_owner is not None:
            return self._client_owner.store.client
        api_key = self.config.api_key or os.getenv("QDRANT_API_KEY") or None
        if self.config.url == ":memory:":
            return QdrantClient(location=":memory:")
        if self.config.url:
            return QdrantClient(url=self.config.url, api_key=api_key)
        if self.config.persist_directory:
            Path(self.config.persist_directory).mkdir(parents=True, exist_ok=True)
            return QdrantClient(path=self.config.persist_directory)
        return QdrantClient(
            url=os.getenv("QDRANT_URL", "http://localhost:6333"),
            api_key=api_key,
        )

    def _embedded_qdrant(self, client):
        """Limit access to qdrant-client 1.20.0 internals to persistent local stores."""
        if self.config.url or not self.config.persist_directory:
            return None
        from qdrant_client.local.qdrant_local import QdrantLocal

        local = getattr(client, "_client", None)
        if not isinstance(local, QdrantLocal) or not local.persistent:
            raise RuntimeError("Cannot verify embedded Qdrant storage")
        return local

    @staticmethod
    def _check_collection_removed(local, name):
        # Use Qdrant's own validated path. Even an empty directory may indicate
        # an interrupted removal. Never remove or adopt it on the user's behalf.
        path = Path(local._collection_path(name))
        try:
            path.lstat()
        except FileNotFoundError:
            return
        raise RuntimeError(
            f"Unregistered Qdrant collection storage for {name!r}. "
            "Stop the writer and inspect the embedded store before reusing this name."
        )

    def _create_qdrant_store(self):
        """Create a Qdrant vector store, creating the collection on first use."""
        try:
            from langchain_qdrant import QdrantVectorStore
            from qdrant_client import models
        except ImportError:
            raise ImportError(
                "qdrant-client and langchain-qdrant are required for Qdrant. "
                "Install them with: pip install -e \".[qdrant]\""
            )

        client = self._qdrant_client()
        try:
            embeddings = self.embeddings.embeddings
            name = self.config.collection_name
            if not client.collection_exists(name):
                local = self._embedded_qdrant(client)
                if local is not None:
                    self._check_collection_removed(local, name)
                size = len(embeddings.embed_query("dimension probe"))
                created = client.create_collection(
                    collection_name=name,
                    vectors_config=models.VectorParams(size=size, distance=models.Distance.COSINE),
                )
                if created is not True:
                    raise RuntimeError("Qdrant did not confirm collection creation")
            return QdrantVectorStore(client=client, collection_name=name, embedding=embeddings)
        except BaseException as exc:
            if self._client_owner is None and client is not self._client_access.client:
                try:
                    client.close()
                except Exception as cleanup:
                    if hasattr(exc, "add_note"):
                        exc.add_note(f"Qdrant cleanup failed: {type(cleanup).__name__}")
            raise

    def _client_without_collection(self):
        """Open only the shared client under an operation or exclusive lease."""
        access = self._client_access
        with access.gate:
            if access.client is None:
                # Going through owner.store would also create the owner's
                # collection, even when only a sibling needs recovery.
                access.client = (self._client_owner or self)._qdrant_client()
            return access.client

    @contextmanager
    def borrow_qdrant_client(self, *, create_collection=True):
        """Lease the client, optionally without initializing a vector store."""
        if self._client_access is None:
            raise ValueError("A Qdrant store is required")
        with self._client_access.operation():
            yield self.store.client if create_collection else self._client_without_collection()

    def _native_filter(self, filter: Optional[Dict[str, Any]]):
        """Translate a metadata dict into the backend's filter type."""
        if not filter or self.config.provider != "qdrant" or not isinstance(filter, dict):
            return filter

        from qdrant_client import models

        conditions = []
        for key, value in filter.items():
            match = (
                models.MatchAny(any=list(value))
                if isinstance(value, (list, tuple, set))
                else models.MatchValue(value=value)
            )
            conditions.append(models.FieldCondition(key=f"metadata.{key}", match=match))
        return models.Filter(must=conditions)

    @managed()
    def add_documents(
        self,
        documents: List[Document],
        ids: Optional[List[str]] = None,
        vectors: Optional[List[List[float]]] = None,
    ) -> List[str]:
        """
        Add (or replace) documents in the vector store.

        Args:
            documents: List of Document objects
            ids: One distinct ID per document. A previously stored ID is overwritten.
            vectors: Their embeddings, already computed (late chunking), one
                per document; FAISS and Qdrant only, other stores embed the
                text again

        Returns:
            List of document IDs
        """
        if ids is not None and len(ids) != len(documents):
            raise ValueError(f"{len(ids)} IDs for {len(documents)} documents")
        if vectors is not None and len(vectors) != len(documents):
            raise ValueError(f"{len(vectors)} vectors for {len(documents)} documents")
        if not documents:
            return []
        if vectors is not None and self.config.provider not in ("faiss", "qdrant"):
            logger.warning(f"{self.config.provider} takes no precomputed vectors: embedding the texts")
            vectors = None
        if self.config.provider == "faiss":
            return self._add_to_faiss(documents, ids, vectors)
        if self.config.provider == "qdrant":
            point_ids = [qdrant_point_id(i) for i in ids] if ids else [str(uuid.uuid4()) for _ in documents]
            if ids is not None and len(set(point_ids)) != len(point_ids):
                raise ValueError("Duplicate Qdrant point IDs after mapping")
            if vectors is not None:
                dimension = _validate_dense_vectors(vectors)
                store = self.store
                params = store.client.get_collection(store.collection_name).config.params.vectors
                if isinstance(params, dict):
                    params = params.get(store.vector_name)
                if params is None or params.size != dimension:
                    raise ValueError("Vector dimension does not match the Qdrant collection")
            if self._journal is None:
                self._upsert_qdrant_vectors(documents, point_ids, vectors)
            else:
                # IDs are distinct across the entire call. Capture one window
                # before its first write, so a failure cannot leave undo work
                # for every subsequent window in a large import.
                size = self._journal.POINT_BATCH_SIZE
                for start in range(0, len(documents), size):
                    window = slice(start, start + size)
                    batch_ids = point_ids[window]
                    self._journal.before_points(self, ids=batch_ids)
                    self._upsert_qdrant_vectors(
                        documents[window], batch_ids, vectors[window] if vectors is not None else None,
                    )
            return ids or point_ids
        return self.store.add_documents(documents, ids=ids)

    def _upsert_qdrant_vectors(
        self,
        documents: List[Document],
        point_ids: List[str | int],
        vectors: Optional[List[List[float]]],
        batch_size: int = 64,
    ) -> None:
        """Check each dense batch directly. LangChain returns IDs without the update status."""
        from qdrant_client import models

        store = self.store
        for start in range(0, len(documents), batch_size):
            stop = start + batch_size
            batch = documents[start:stop]
            texts = [doc.page_content for doc in batch]
            batch_vectors = store.embeddings.embed_documents(texts) if vectors is None else vectors[start:stop]
            if len(batch_vectors) != len(batch):
                raise RuntimeError("Embedding count mismatch")
            payloads = store._build_payloads(
                texts, [doc.metadata for doc in batch], store.content_payload_key, store.metadata_payload_key,
            )
            result = store.client.upsert(
                collection_name=store.collection_name,
                points=[
                    models.PointStruct(id=point_id, vector={store.vector_name: vector}, payload=payload)
                    for point_id, vector, payload in zip(
                        point_ids[start:stop], batch_vectors, payloads, strict=True
                    )
                ],
                wait=True,
            )
            require_completed(result)

    def _add_to_faiss(
        self,
        documents: List[Document],
        ids: Optional[List[str]] = None,
        vectors: Optional[List[List[float]]] = None,
    ) -> List[str]:
        """Add documents to FAISS, overwriting documents that reuse an ID."""
        from langchain_community.vectorstores import FAISS

        ids = list(ids) if ids else [str(uuid.uuid4()) for _ in documents]
        if any(isinstance(i, bool) or not isinstance(i, (str, int)) for i in ids):
            raise ValueError("Expected string or integer FAISS document IDs")
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate FAISS document IDs")
        texts = [doc.page_content for doc in documents]
        metadatas = [doc.metadata for doc in documents]
        if self.store is None:
            if vectors is None:
                self._store = FAISS.from_documents(documents, self.embeddings.embeddings, ids=ids)
            else:
                _validate_dense_vectors(vectors)
                self._store = FAISS.from_embeddings(
                    list(zip(texts, vectors)), self.embeddings.embeddings, metadatas=metadatas, ids=ids,
                )
        else:
            existing = set(self._store.index_to_docstore_id.values())
            # Compute embeddings before deleting existing IDs; provider failure
            # must not destroy a valid earlier version.
            replaced = [doc_id for doc_id in ids if doc_id in existing]
            if vectors is None:
                vectors = self.embeddings.embeddings.embed_documents(texts)
            if len(vectors) != len(documents):
                raise RuntimeError("Embedding count mismatch")
            _validate_dense_vectors(vectors, self._store.index.d)
            if replaced:
                self._store.delete(replaced)
            self._store.add_embeddings(
                list(zip(texts, vectors)),
                metadatas=metadatas,
                ids=ids,
            )
        return ids

    @managed(search=True)
    def similarity_search(
        self,
        query: str,
        k: int = 4,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> List[Document]:
        """
        Search for similar documents.

        Args:
            query: Search query
            k: Number of results to return
            filter: Metadata filter
            **kwargs: Additional search parameters

        Returns:
            List of similar Document objects
        """
        return self.store.similarity_search(
            query,
            k=k,
            filter=self._native_filter(filter),
            **kwargs
        )

    @managed(search=True)
    def similarity_search_with_score(
        self,
        query: str,
        k: int = 4,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> List[tuple]:
        """
        Search for similar documents with scores.

        FAISS and Chroma return distances (lower is better), Qdrant returns
        cosine similarity (higher is better).

        Args:
            query: Search query
            k: Number of results to return
            filter: Metadata filter

        Returns:
            List of (Document, score) tuples
        """
        return self.store.similarity_search_with_score(
            query,
            k=k,
            filter=self._native_filter(filter),
            **kwargs
        )

    @managed()
    def delete(
        self,
        ids: Optional[List[str]] = None,
        filter: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Delete documents from vector store.

        Args:
            ids: Document IDs to delete (unknown IDs are ignored)
            filter: Metadata filter for deletion
        """
        if self.config.provider == "faiss":
            store = self.store
            if store is None:
                return
            existing = set(store.index_to_docstore_id.values())
            if filter:
                ids = [
                    doc_id for doc_id in existing
                    if metadata_matches(store.docstore.search(doc_id).metadata, filter)
                ]
            ids = [doc_id for doc_id in ids or [] if doc_id in existing]
            if ids:
                store.delete(ids)
            return

        if self.config.provider == "qdrant":
            from qdrant_client import models

            if ids:
                selector = models.PointIdsList(points=[qdrant_point_id(i) for i in ids])
            elif filter:
                selector = models.FilterSelector(filter=self._native_filter(filter))
            else:
                return
            if self._journal is not None:
                if ids:
                    self._journal.before_points(self, ids=selector.points)
                else:
                    self._journal.before_points(self, selector=selector.filter)
            result = self.store.client.delete(
                collection_name=self.config.collection_name,
                points_selector=selector,
                wait=True,
            )
            require_completed(result)
            return

        if ids:
            self.store.delete(ids)
        elif filter:
            self.store.delete(filter=filter)

    @managed()
    def get_all_documents(self) -> List[Document]:
        """Every stored document with its metadata, e.g. to rebuild BM25 after a restart."""
        provider = self.config.provider
        if provider == "faiss":
            store = self.store
            if store is None:
                return []
            return [
                store.docstore.search(doc_id)
                for doc_id in store.index_to_docstore_id.values()
            ]

        if provider == "qdrant":
            store = self.store
            documents, offset = [], None
            while True:
                points, offset = store.client.scroll(
                    collection_name=self.config.collection_name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload or {}
                    documents.append(Document(
                        page_content=payload.get(store.content_payload_key, ""),
                        metadata=payload.get(store.metadata_payload_key) or {},
                    ))
                if offset is None:
                    return documents

        data = self.store.get(include=["documents", "metadatas"])
        return [
            Document(page_content=text, metadata=metadata or {})
            for text, metadata in zip(data["documents"], data["metadatas"])
        ]

    @managed()
    def count(self) -> int:
        """Number of stored documents."""
        if self.config.provider == "faiss":
            return self.store.index.ntotal if self.store is not None else 0
        if self.config.provider == "qdrant":
            return self.store.client.count(
                collection_name=self.config.collection_name, exact=True
            ).count
        return len(self.get_all_documents())

    def health(self) -> Dict[str, Any]:
        """Whether the backend answers; raises when it does not."""
        info: Dict[str, Any] = {"provider": self.config.provider}
        if self.config.provider == "qdrant":
            info["collection"] = self.config.collection_name
            info["points"] = self.count()
        return info

    @managed()
    def collection_names(self) -> List[str]:
        """
        Collections at this store's location: Qdrant collections, or the FAISS
        index files of the persist directory (empty for other backends).
        """
        if self.config.provider == "qdrant":
            client = self._client_without_collection()
            return sorted(collection.name for collection in client.get_collections().collections)
        if self.config.provider == "faiss" and self.config.persist_directory:
            directory = Path(self.config.persist_directory)
            return sorted(path.stem for path in directory.glob("*.faiss")) if directory.is_dir() else []
        return []

    def _drop_embedded_collection(self, client, local, name):
        # QdrantLocal drops its reference and ignores rmtree errors. SQLite
        # can still hold the file open on Windows, even in a quiet process.
        # Close only the exact registered collection under the exclusive lease.
        collection = local.collections.get(name)
        if collection is None:
            raise ValueError("Cannot drop an embedded Qdrant alias")
        try:
            collection.close()
            delete_qdrant_collection(client, name)
        except BaseException as exc:
            # A closed collection may still be registered. Discard the shared
            # client so siblings can reopen cleanly.
            try:
                (self._client_owner or self)._release_qdrant()
            except Exception as cleanup:
                if hasattr(exc, "add_note"):
                    exc.add_note(f"Qdrant cleanup failed: {type(cleanup).__name__}")
            raise

    def drop(self) -> None:
        """Delete this collection and everything in it (Qdrant collection, FAISS files)."""
        name = self.config.collection_name
        if self.config.provider == "qdrant":
            access = self._client_access
            with access.exclusive():
                client = self._client_without_collection()
                local = self._embedded_qdrant(client)
                exists = client.collection_exists(name)
                # A lost acknowledgement can mean the collection is already gone.
                # Retire every handle for this name before sending the delete so
                # an old retriever cannot reach a later collection with that name.
                access.invalidate(name)
                if exists:
                    if local is None:
                        delete_qdrant_collection(client, name)
                    else:
                        self._drop_embedded_collection(client, local, name)
                # Closing a memory client would erase every other collection.
                if self._client_owner is None and self.config.url != ":memory:":
                    self._release_qdrant()
                if local is not None:
                    self._check_collection_removed(local, name)
            return
        elif self.config.provider == "faiss":
            if self.config.persist_directory:
                for suffix in (".faiss", ".pkl"):
                    (Path(self.config.persist_directory) / f"{name}{suffix}").unlink(missing_ok=True)
        elif self._store is not None or self.config.provider == "chroma":
            self.store.delete_collection()
        self._store = None

    def _release_qdrant(self) -> None:
        access = self._client_access
        if self._client_owner is not None:
            self._store = None
            access.open_stores.discard(self)
            return
        client, access.client = access.client, None
        access.invalidate()
        if client is not None:
            client.close()

    def close(self) -> None:
        """Release the backend (an embedded Qdrant store locks its directory)."""
        if self._client_access is not None:
            with self._client_access.exclusive():
                self._release_qdrant()
            return
        client = getattr(self._store, "client", None)
        if client is not None and hasattr(client, "close"):
            client.close()
        self._store = None

    @managed()
    def get_retriever(
        self,
        search_type: str = "similarity",
        k: int = 4,
        **kwargs
    ):
        """
        Get a retriever interface.

        Args:
            search_type: Type of search ('similarity', 'mmr', 'similarity_score_threshold')
            k: Number of results
            **kwargs: Additional retriever parameters

        Returns:
            Retriever instance
        """
        retriever = self.store.as_retriever(
            search_type=search_type,
            search_kwargs={"k": k, **kwargs}
        )
        if self._client_access is not None:
            return ManagedRetriever.bind_store(self, retriever)
        return retriever

    def persist(self) -> None:
        """Save the store to disk where the backend does not do it itself (FAISS)."""
        if self.config.provider == "faiss" and self._store and self.config.persist_directory:
            Path(self.config.persist_directory).mkdir(parents=True, exist_ok=True)
            self._store.save_local(
                self.config.persist_directory,
                index_name=self.config.collection_name,
            )

    @classmethod
    def from_existing(
        cls,
        provider: str,
        embeddings,
        persist_directory: str,
        collection_name: str = "default",
        **kwargs
    ) -> "VectorStoreManager":
        """
        Load existing vector store.

        Args:
            provider: Vector store provider
            embeddings: Embeddings instance
            persist_directory: Directory with existing data
            collection_name: Collection name
            **kwargs: Additional arguments

        Returns:
            VectorStoreManager instance
        """
        manager = cls(
            provider=provider,
            embeddings=embeddings,
            collection_name=collection_name,
            persist_directory=persist_directory,
            **kwargs
        )

        # Force creation of store
        _ = manager.store

        return manager


# Convenience functions
def create_faiss_store(embeddings, documents: Optional[List[Document]] = None):
    """
    Create FAISS vector store.

    Args:
        embeddings: Embeddings instance
        documents: Optional documents to add

    Returns:
        VectorStoreManager instance
    """
    store = VectorStoreManager(provider="faiss", embeddings=embeddings)
    if documents:
        store.add_documents(documents)
    return store


def create_chroma_store(
    embeddings,
    persist_directory: str = "./chroma_db",
    collection_name: str = "default"
):
    """
    Create ChromaDB vector store.

    Args:
        embeddings: Embeddings instance
        persist_directory: Directory for persistence
        collection_name: Collection name

    Returns:
        VectorStoreManager instance
    """
    return VectorStoreManager(
        provider="chroma",
        embeddings=embeddings,
        persist_directory=persist_directory,
        collection_name=collection_name,
    )
