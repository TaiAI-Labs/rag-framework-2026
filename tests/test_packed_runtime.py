"""Opt-in packed BM25 through the public retrieval and ingestion paths."""
import numpy as np
import pytest
from langchain_core.documents import Document

from src.core.packed_bm25 import PackedBM25
from src.core.retriever import RetrieverManager
from src.core.vector_store import VectorStoreManager
from src.rag.knowledge_bases import KnowledgeBases
from tests.fakes import fake_embeddings_manager
from tests.test_knowledge_bases import HAS_QDRANT, default_pipeline, factory


def test_packed_is_opt_in(monkeypatch):
    monkeypatch.delenv("RAG_BM25_ENGINE", raising=False)
    assert RetrieverManager(None)._bm25_engine == "legacy"
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed_prefix")
    with pytest.raises(ValueError, match="RAG_BM25_ENGINE"):
        RetrieverManager(None)
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    docs = [Document(page_content="test")]
    assert RetrieverManager(None, documents=docs, use_hybrid=False)._bm25 is None
    monkeypatch.setattr(RetrieverManager, "_tokenize_for_bm25", lambda self, text: [])
    empty = RetrieverManager(None, documents=[Document(page_content="")], use_hybrid=True)
    assert empty._bm25 is empty._bm25_folded is None


@pytest.mark.parametrize("adaptive,coverage", [("off", "off"), ("on", "on")])
def test_packed_scores_ranking_and_refresh(monkeypatch, adaptive, coverage):
    monkeypatch.setenv("RAG_ADAPTIVE_HYBRID", adaptive)
    monkeypatch.setenv("RAG_LEXICAL_COVERAGE", coverage)
    texts = ["Thạch Sanh", "Tấm Cám", "Cá bống", "Thạch Sanh", "Đường xa", "Tấm"]
    docs = [Document(page_content=t, metadata={"source": str(i), "group": i % 2})
            for i, t in enumerate(texts)]
    store = VectorStoreManager("faiss", fake_embeddings_manager())
    store.add_documents(docs, ids=[str(i) for i in range(len(docs))])
    monkeypatch.setenv("RAG_BM25_ENGINE", "compact")
    reference = RetrieverManager(store, documents=docs, use_hybrid=True)
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    candidate = RetrieverManager(store, documents=docs, use_hybrid=True)
    assert isinstance(candidate._bm25, PackedBM25)
    assert isinstance(candidate._bm25_folded, PackedBM25)
    for query in ("Thạch Sanh", "thach sanh", "Tấm Tấm", "duong xa", "unknown"):
        a, b = reference._bm25_scores(query), candidate._bm25_scores(query)
        np.testing.assert_array_equal(a, b)
        np.testing.assert_array_equal(np.argsort(a), np.argsort(b))
        for filt in (None, {"group": 1}):
            assert reference.hybrid_search(query, k=3, filter=filt) == candidate.hybrid_search(
                query, k=3, filter=filt)

    old = candidate._bm25_scores("tam")
    changed = [docs[3], docs[0], docs[2], Document(page_content="Mới")]
    updated = RetrieverManager(store, documents=changed, use_hybrid=True,
                               previous_frequency_cache=candidate._bm25_frequency_cache)
    assert updated._bm25_frequency_stats == {"hits": 3, "misses": 1}
    assert texts[1] not in updated._bm25_frequency_cache
    assert "Mới" not in candidate._bm25_frequency_cache
    np.testing.assert_array_equal(candidate._bm25_scores("tam"), old)
    monkeypatch.setenv("RAG_BM25_ENGINE", "compact")
    rebuilt = RetrieverManager(store, documents=changed, use_hybrid=True)
    for query in ("moi", "Mới", "tam", "Thạch Sanh"):
        np.testing.assert_array_equal(updated._bm25_scores(query), rebuilt._bm25_scores(query))


def test_rejected_folded_index_never_publishes_partial_state(monkeypatch):
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    monkeypatch.setattr(RetrieverManager, "_tokenize_for_bm25", lambda self, text: [text])
    manager = RetrieverManager(None, documents=[Document(page_content="first")], use_hybrid=True)
    before = (manager._bm25, manager._bm25_folded, manager._bm25_docs,
              manager._bm25_frequency_cache, manager._bm25_frequency_stats)
    # A single primary term fits. The much larger folded vocabulary does not.
    monkeypatch.setattr("src.core.packed_bm25.MAX_BUFFER_BYTES", 64)
    with pytest.raises(ValueError, match="budget"):
        manager._init_bm25([Document(page_content="one two three four")])
    after = (manager._bm25, manager._bm25_folded, manager._bm25_docs,
             manager._bm25_frequency_cache, manager._bm25_frequency_stats)
    assert all(a is b for a, b in zip(before, after, strict=True))


@pytest.mark.skipif(not HAS_QDRANT, reason="requires embedded Qdrant")
@pytest.mark.parametrize("single_filter", ["off", "on"])
def test_packed_named_kb_failed_refresh_and_restart(monkeypatch, tmp_path, single_filter):
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", single_filter)

    def open_store():
        return default_pipeline(monkeypatch, tmp_path, "qdrant",
                                transaction_journal_path=str(tmp_path / "undo.sqlite3"))

    default = open_store()
    hr = KnowledgeBases(default, factory).get("hr", create=True)
    try:
        default.add_texts(["Thạch Sanh"], [{"source": "story"}])
        hr.add_texts(["Nghỉ phép"], [{"source": "policy"}])
        stable = default._retriever
        prior = hr._retriever
        assert isinstance(prior._bm25, PackedBM25)
        assert prior._bm25_frequency_cache.keys().isdisjoint(stable._bm25_frequency_cache)
        before = prior._bm25_scores("nghi phep")
        # Exceed the budget only for the larger generation. Recovery must
        # rebuild the previous index and roll back the durable insert.
        with monkeypatch.context() as limit:
            limit.setattr("src.core.packed_bm25.MAX_BUFFER_BYTES", 128)
            with pytest.raises(ValueError, match="budget"):
                hr.add_texts(["a b c d e f g h i j k l m"], [{"source": "rejected"}])
        assert not hr.index_recovery_required
        assert hr.num_chunks == 1
        assert {d.metadata["source"] for d in hr.vector_store.get_all_documents()} == {"policy"}
        assert hr._retriever._bm25_single_filter == single_filter
        assert hr.retrieve("nghi phep", filter={"source": "policy"})
        assert not hr.retrieve("nghi phep", filter={"source": "rejected"})
        np.testing.assert_array_equal(hr._retriever._bm25_scores("nghi phep"), before)
        np.testing.assert_array_equal(prior._bm25_scores("nghi phep"), before)
        assert default._retriever is stable
        hr.add_texts(["Lương tháng"], [{"source": "salary"}])
        assert hr.delete_documents({"source": "policy"}) == 1
        assert default._retriever is stable
    finally:
        hr.close_transaction_journal()
        default.close_transaction_journal()
        default.vector_store.close()

    default = open_store()
    hr = KnowledgeBases(default, factory).get("hr")
    try:
        assert isinstance(hr._retriever._bm25_folded, PackedBM25)
        assert hr._retriever._bm25_single_filter == single_filter
        assert not hr.retrieve("nghi phep", filter={"source": "policy"})
        assert hr.retrieve("luong thang", filter={"source": "salary"})
        assert {d.metadata["source"] for d in hr.retrieve("luong thang")} == {"salary"}
        assert {d.metadata["source"] for d in default.retrieve("luong thang")} == {"story"}
        assert hr.delete_documents({"source": "salary"}) == 1
        assert hr._retriever is None
    finally:
        hr.close_transaction_journal()
        default.close_transaction_journal()
        default.vector_store.close()
