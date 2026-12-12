"""
Knowledge bases
===============

Several knowledge bases in one process, e.g. "hr", "products" and the
default one, each searched and answered on its own. Every knowledge base is a
collection of its own (with its own card and graph collections), so a
question never reaches another knowledge base's documents, whatever the
filters, and BM25 counts words of its own documents only. The default
knowledge base is the configured collection as before; one named "hr" lives
in "<collection>--hr".

All of them share one embedding model, reranker, LLM and Qdrant client: a
new knowledge base costs its chunks and BM25 index, not another model in
memory. They are created on first write, found again after a restart
(Qdrant collections, FAISS index files) and can be dropped whole.

Access is per knowledge base: the API maps API keys to the knowledge bases
they may use (KB_ACCESS). Documents that need different access go to
different knowledge bases.
"""

import logging
import re
import threading
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger(__name__)

DEFAULT_KB = "default"
# Lowercase letters, digits and hyphens: safe in collection and file names, and
# never "__", which marks a knowledge base's card and graph collections.
KB_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")
SEPARATOR = "--"
# Collections a pipeline keeps beside its chunks (AdvancedRAG): dropped with it.
COMPANION_SUFFIXES = ("__cards", "__graph", "__communities")


def valid_name(name: Optional[str]) -> bool:
    return isinstance(name, str) and KB_NAME.fullmatch(name) is not None


class KnowledgeBases:
    """Named AdvancedRAG pipelines over one set of models."""

    def __init__(self, default: Any, factory: Callable[..., Any]):
        """
        Args:
            default: The default knowledge base's pipeline
            factory: Builds another knowledge base's pipeline with the same
                settings from keyword arguments ``vector_store``, ``llm``,
                ``reranker`` and ``reranker_model``. A journaled default also
                supplies a per-KB ``transaction_journal_path``, e.g.
                ``lambda **shared: AdvancedRAG(**{**settings, **shared})``
        """
        self.default = default
        self._factory = factory
        self._pipelines: Dict[str, Any] = {}
        self._lock = threading.RLock()

    @property
    def _base(self) -> str:
        return self.default.vector_store.config.collection_name

    def collection(self, name: str) -> str:
        """The collection a knowledge base's chunks live in."""
        return self._base if name == DEFAULT_KB else f"{self._base}{SEPARATOR}{name}"

    def _stored(self) -> List[str]:
        """Knowledge bases found in the store (created earlier, maybe before a restart)."""
        prefix = f"{self._base}{SEPARATOR}"
        try:
            names = self.default.vector_store.collection_names()
        except Exception as e:
            logger.warning(f"Could not list the store's collections: {e}")
            return []
        return [
            name[len(prefix):] for name in names
            if name.startswith(prefix) and valid_name(name[len(prefix):])
        ]

    def names(self) -> List[str]:
        """Every knowledge base: the default one first, then the others by name."""
        with self._lock:
            others = set(self._pipelines) | set(self._stored())
        return [DEFAULT_KB] + sorted(others - {DEFAULT_KB})

    def exists(self, name: str) -> bool:
        return name == DEFAULT_KB or name in self.names()

    def get(self, name: Optional[str] = None, create: bool = False) -> Optional[Any]:
        """
        The pipeline of a knowledge base; None when it does not exist and
        ``create`` is False. A stored one is loaded with its chunks.

        Raises:
            ValueError: invalid name
        """
        name = name or DEFAULT_KB
        if not valid_name(name):
            raise ValueError(f"Invalid knowledge base name: {name!r} (lowercase letters, digits, hyphens)")
        if name == DEFAULT_KB:
            return self.default
        with self._lock:
            pipeline = self._pipelines.get(name)
            if pipeline is None and (create or name in self._stored()):
                pipeline = self._build(name)
                self._pipelines[name] = pipeline
            return pipeline

    def _build(self, name: str) -> Any:
        reranker, reranker_model = self._reranker()
        logger.info(f"Opening knowledge base {name!r}")
        options = {}
        journal = self.default._journal
        if journal is not None:
            # One lease and undo log per collection family, beside the default journal.
            path = journal.path
            options["transaction_journal_path"] = str(
                path.with_name(f"{path.name}.kb-{name}.sqlite3")
            )
        return self._factory(
            vector_store=self.default.vector_store.sibling(self.collection(name)),
            llm=self.default.llm,
            reranker=reranker,
            reranker_model=reranker_model,
            **options,
        )

    @property
    def recovery_required(self) -> bool:
        """Report failed rollbacks without opening every collection on each probe."""
        with self._lock:
            return any(pipeline.index_recovery_required for pipeline in self._pipelines.values())

    def close_journals(self) -> None:
        """Release child leases before the default owner shuts down."""
        with self._lock:
            for pipeline in self._pipelines.values():
                pipeline.close_transaction_journal()

    def _reranker(self):
        """The loaded cross-encoder to share, loading it once if no pipeline has yet."""
        loaded = [
            (rag._shared_reranker, rag._shared_reranker_model)
            for rag in [self.default, *self._pipelines.values()] if rag._shared_reranker is not None
        ] + [
            (rag._retriever._reranker, rag._retriever.active_reranker_model)
            for rag in [self.default, *self._pipelines.values()]
            if getattr(rag._retriever, "_reranker", None) is not None
        ]
        if loaded:
            return loaded[0]
        if not self.default.use_reranking:
            return None, None
        from src.core.retriever import RetrieverManager

        loader = RetrieverManager(
            vector_store=None, use_reranking=True, reranker_model=self.default._shared_reranker_model,
        )
        if loader._reranker is not None:
            # The default pipeline takes it too, so it does not load a second copy later.
            self.default._shared_reranker = loader._reranker
            self.default._shared_reranker_model = loader.active_reranker_model
        return loader._reranker, loader.active_reranker_model

    def drop(self, name: str) -> bool:
        """
        Delete a knowledge base with all its documents, cards and graph.

        Returns False when it does not exist.

        Raises:
            ValueError: the default knowledge base (empty it with delete_documents instead)
        """
        if name == DEFAULT_KB:
            raise ValueError("The default knowledge base cannot be dropped")
        if not valid_name(name):
            raise ValueError(f"Invalid knowledge base name: {name!r}")
        with self._lock:
            pipeline = self.get(name)
            if pipeline is None:
                return False
            collection = self.collection(name)
            with pipeline._ingest_lock, pipeline._index_lock.write():
                pipeline._assert_index_available()
                # Invalidate outstanding references before releasing the lease.
                pipeline._index_failed = True
                try:
                    for suffix in (*COMPANION_SUFFIXES, ""):
                        self.default.vector_store.sibling(collection + suffix).drop()
                finally:
                    pipeline.close_transaction_journal()
                    del self._pipelines[name]
                pipeline._chunks, pipeline._documents, pipeline._retriever = [], [], None
        logger.info(f"Dropped knowledge base {name!r}")
        return True

    def stats(self, name: str) -> Optional[Dict[str, Any]]:
        """Counts of a knowledge base; None when it does not exist."""
        pipeline = self.get(name)
        if pipeline is None:
            return None
        return {
            "name": name,
            "collection": self.collection(name),
            "documents": pipeline.num_documents,
            "chunks": pipeline.num_chunks,
            "cards": pipeline.num_cards,
        }
