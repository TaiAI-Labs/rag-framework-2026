"""Ordered candidate parity for the opt-in BM25 scan and offline experiment."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest
from langchain_core.documents import Document

from scripts import benchmark_bm25_selection as bench
from scripts.benchmark_retrieval_memory import cases
from src.core.adaptive_hybrid import plan_hybrid
from src.core.retriever import RetrieverManager, _scan_single_filter
from src.core.vector_store import VectorStoreManager, metadata_matches
from tests.fakes import fake_embeddings_manager


@pytest.mark.parametrize("where", [
    None, {}, {"group": 0}, {"group": 99}, {"kind": "đỏ"}, {"missing": None},
    {"group": [0, 2]}, {"group": ()}, {"group": {2, 3}}, {"group": (1, 2)},
    {"group": 2, "kind": "đỏ"}, {"group": [0, 1], "kind": "xanh"},
])
def test_scan_matches_global_permutation_for_ties_and_negative_scores(where):
    docs = [Document(page_content="trùng", metadata={} if i % 9 == 0 else
                     {"group": i % 5, "kind": "đỏ" if i % 2 else "xanh"}) for i in range(137)]
    rng = np.random.default_rng(25)
    for scores in (np.zeros(len(docs)), rng.integers(-2, 3, len(docs)).astype(float),
                   rng.normal(size=len(docs))):
        order = np.argsort(scores)[::-1]
        expected = [(docs[i], scores[i]) for i in order
                    if not where or metadata_matches(docs[i].metadata, where)]
        for depth in (1, 8, 10, 15, len(docs) + 1):
            for select in bench.SCANS.values():
                result = select(docs, scores, order, depth, where)
                bench.check_rows(result, expected[:depth])


def test_single_reads_live_metadata_and_filter():
    a, b = [Document(page_content="same", metadata={"group": i}) for i in (1, 2)]
    scores = np.array([3.0, 2.0])
    order = np.argsort(scores)[::-1]
    where = {"group": 1}
    assert _scan_single_filter([a, b], scores, order, 1, where)[0][0] is a
    a.metadata["group"], b.metadata["group"] = 2, 1
    assert _scan_single_filter([a, b], scores, order, 1, where)[0][0] is b
    where["group"] = 2
    assert _scan_single_filter([a, b], scores, order, 1, where)[0][0] is a


def test_explicit_opt_in_at_construction(monkeypatch):
    monkeypatch.delenv("RAG_BM25_SINGLE_FILTER", raising=False)
    original = RetrieverManager(None)
    assert original._bm25_single_filter == "off"
    monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", " ON ")
    assert RetrieverManager(None)._bm25_single_filter == "on"
    assert original._bm25_single_filter == "off"
    monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", "enabled")
    with pytest.raises(ValueError, match="RAG_BM25_SINGLE_FILTER"):
        RetrieverManager(None)


@pytest.mark.parametrize("where,fast", [
    ({"group": 1}, True), ({"kind": "x"}, True), ({"v": 1.25}, True), ({"flag": False}, True),
    ({"v": None}, False), ({"group": [1, 2]}, False), ({"kind": ("x",)}, False),
    ({"flag": {False}}, False), ({"kind": "x", "v": 1.25}, False), ({"n": np.int64(1)}, False),
])
def test_specialization_keeps_generic_filter_semantics(monkeypatch, where, fast):
    doc = Document(page_content="d", metadata={"group": 1, "kind": "x", "v": 1.25, "flag": False})
    calls = []

    def record(metadata, criteria):
        calls.append(criteria)
        return metadata_matches(metadata, criteria)

    monkeypatch.setattr("src.core.retriever._metadata_matches", record)
    rows = _scan_single_filter([doc], [0.0], [0], 1, where)
    assert bool(rows) == metadata_matches(doc.metadata, where)
    assert calls == ([] if fast else [where])


@pytest.mark.parametrize("mode", ["off", "on"])
@pytest.mark.parametrize("query", ['hồ sơ', 'Tìm "tài liệu"', 'Tài liệu này là gì', 'So sánh tài liệu'])
def test_control_matches_candidates_consumed_by_hybrid_search(monkeypatch, query, mode):
    """Observe the real guard input, including tied candidates beyond final k."""
    monkeypatch.setenv("RAG_LEXICAL_COVERAGE", "on")
    monkeypatch.setenv("RAG_ADAPTIVE_HYBRID", "on")
    monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", mode)
    docs = [Document(page_content=f"tài liệu {i}", metadata={"group": i % 3}) for i in range(103)]
    scores = np.zeros(len(docs))
    scores[0], scores[4] = 20, 10
    where = {"group": 1}
    depth = plan_hybrid(query, 5).candidate_k
    observed = []
    scans = []

    def record(*args):
        scans.append(args[-1])
        return _scan_single_filter(*args)

    def dense(question, k, filter):
        assert (question, k, filter) == (query, depth, where)
        return []

    def capture(ranked, k):
        assert k == 5
        observed.extend(ranked)

    monkeypatch.setattr("src.core.lexical_coverage.protected_lexical_document", capture)
    monkeypatch.setattr("src.core.retriever._scan_single_filter", record)
    manager = RetrieverManager(SimpleNamespace(similarity_search_with_score=dense))
    manager._bm25, manager._bm25_docs = object(), docs
    monkeypatch.setattr(manager, "_bm25_scores", lambda q: scores)
    selected = manager.hybrid_search(query, k=5, filter=where)
    assert len(observed) == depth and selected[0] is docs[4]
    assert scans == ([where] if mode == "on" else [])
    for select in bench.SCANS.values():
        bench.check_rows(select(docs, scores, np.argsort(scores)[::-1], depth, where), observed)


@pytest.mark.parametrize("engine", ["legacy", "postings", "compact", "compact_prefix", "packed"])
def test_embedded_qdrant_hybrid_parity(monkeypatch, engine):
    pytest.importorskip("langchain_qdrant")
    monkeypatch.setenv("RAG_BM25_ENGINE", engine)
    monkeypatch.setenv("RAG_LEXICAL_COVERAGE", "on")
    monkeypatch.setenv("RAG_ADAPTIVE_HYBRID", "on")
    docs = [Document(page_content="Tài liệu chung" if i % 7 else "Thạch Sanh đánh đàn",
                     metadata={"group": i % 3, "source": f"doc-{i}", "kind": f"m{i % 2}"})
            for i in range(68)]
    store = VectorStoreManager("qdrant", fake_embeddings_manager(64), url=":memory:")
    try:
        store.add_documents(docs, ids=[str(i) for i in range(len(docs))])
        monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", "off")
        control = RetrieverManager(store, documents=docs, use_hybrid=True)
        monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", "on")
        candidate = RetrieverManager(store, documents=docs, use_hybrid=True)
        for query, where in (("Thạch Sanh", {"group": 1}), ("thach sanh", {"group": 0}),
                             ("unknown", {"kind": "m1"}), ("So sánh tài liệu", {"group": 10}),
                             ('"tài liệu"', {"group": [1, 2]}), ("Tài liệu", None),
                             ("tài liệu", {"group": 2, "kind": "m0"})):
            for weights in ({}, {"bm25_weight": 0.0}):
                ref = control.hybrid_search(query, k=5, filter=where, **weights)
                result = candidate.hybrid_search(query, k=5, filter=where, **weights)
                assert result == ref
                assert len(result) == (0 if where == {"group": 10} else 5)
                assert all(metadata_matches(doc.metadata, where or {}) for doc in result)
    finally:
        store.close()


def test_concurrent_queries_keep_request_filters_separate(monkeypatch):
    monkeypatch.setenv("RAG_BM25_SINGLE_FILTER", "on")
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    monkeypatch.setattr(RetrieverManager, "_tokenize_for_bm25", lambda self, s: s.split())
    docs = [Document(page_content="chung", metadata={"source": str(i), "group": i % 8})
            for i in range(500)]
    store = SimpleNamespace(similarity_search_with_score=lambda *args, **kwargs: [])
    manager = RetrieverManager(store, documents=docs, use_hybrid=True)
    queries = [{"group": n % 9} for n in range(90)]

    def run(where):
        results = manager.hybrid_search("chung", k=5, filter=where)
        return [doc.metadata["group"] for doc in results]

    with ThreadPoolExecutor(max_workers=10) as pool:
        outputs = list(pool.map(run, queries))
    assert outputs == [[n % 9] * 5 if n % 9 != 8 else [] for n in range(90)]


def test_identity_score_and_order_are_strict():
    a, b = Document(page_content="same"), Document(page_content="same")
    for rows in ([], [(b, 0.0), (a, 0.0)], [(a, -0.0), (b, 0.0)], [(a, 0.0), (a, 0.0)]):
        with pytest.raises(ValueError, match="identity"):
            bench.check_rows(rows, [(a, 0.0), (b, 0.0)])


def synthetic():
    docs = [Document(page_content="", metadata={"source": f"doc-{i}", "group": i % 100})
            for i in range(2000)]
    queries = list(cases(len(docs)))
    targets = {q: i for q, i, _ in queries}

    def score(q):
        values = np.zeros(len(docs))
        values[targets[q]] = 1.0
        return values

    return SimpleNamespace(_bm25_docs=docs, _bm25_scores=score), queries


def test_threaded_scans_and_injected_tie_reordering(monkeypatch):
    retriever, queries = synthetic()
    jobs, checks = bench.prepare(retriever, queries)
    assert checks["by_route"] == dict.fromkeys(bench.DEPTHS, 20)
    assert checks["ties_at_cutoff"] == 80
    assert checks["candidates_per_pass"] == 860
    assert checks["subset_top1_mismatches"] == 0
    assert 0 <= checks["subset_set_mismatches"] <= checks["subset_sort_mismatches"] <= 80
    assert 860 <= checks["examined_per_pass"] <= len(jobs) * len(retriever._bm25_docs)
    assert all(not scores.flags.writeable for scores, *_ in jobs)
    for arm in bench.SCANS:
        result = bench.measure(retriever._bm25_docs, jobs, 5, arm)
        assert result["queries"] == 80
        assert result["mean_ms"] == pytest.approx(result["mean_sort_ms"] + result["mean_filter_ms"])

    def reorder(*args):
        rows = _scan_single_filter(*args)
        rows[-2], rows[-1] = rows[-1], rows[-2]
        return rows

    monkeypatch.setitem(bench.SCANS, "single", reorder)
    with pytest.raises(ValueError, match="order"):
        bench.measure(retriever._bm25_docs, jobs, 5, "single")


def test_invalid_samples_fail_before_timing():
    retriever, queries = synthetic()
    with pytest.raises(ValueError, match="coverage"):
        bench.prepare(retriever, queries[:1])
    with pytest.raises(ValueError, match="target"):
        bench.prepare(retriever, [(queries[0][0], 101, 1)])
    for values in (np.full(2000, np.nan), np.ones(1999)):
        retriever._bm25_scores = lambda _: values
        with pytest.raises(ValueError, match="score array"):
            bench.prepare(retriever, queries)


def test_both_engines_and_refresh_share_scores_and_rankings(monkeypatch):
    monkeypatch.setenv("RAG_BM25_ENGINE", "legacy")
    monkeypatch.setattr(RetrieverManager, "_tokenize_for_bm25", lambda self, text: text.lower().split())
    monkeypatch.setattr(bench, "LEVELS", (1,))
    compact, packed = (bench.run(engine, 2000) for engine in ("compact", "packed"))
    assert RetrieverManager(None)._bm25_engine == "legacy"
    assert compact["before"] != compact["after"]
    for key in ("before", "after", "coverage", "after_refresh"):
        assert compact[key] == packed[key]
    for report in (compact, packed):
        assert len(report["passes"]) == 18
        for repeat in range(1, 7):
            block = [row for row in report["passes"] if row["repeat"] == repeat]
            assert {row["arm"] for row in block} == set(bench.SCANS)
            assert all(row["queries"] == 80 for row in block)
