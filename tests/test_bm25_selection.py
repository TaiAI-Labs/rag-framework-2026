"""Ordered candidate parity for the offline BM25 scan experiment."""
from types import SimpleNamespace

import numpy as np
import pytest
from langchain_core.documents import Document

from scripts import benchmark_bm25_selection as bench
from scripts.benchmark_retrieval_memory import cases
from src.core.adaptive_hybrid import plan_hybrid
from src.core.retriever import RetrieverManager
from src.core.vector_store import metadata_matches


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
    assert bench.single([a, b], scores, order, 1, where)[0][0] is a
    a.metadata["group"], b.metadata["group"] = 2, 1
    assert bench.single([a, b], scores, order, 1, where)[0][0] is b
    where["group"] = 2
    assert bench.single([a, b], scores, order, 1, where)[0][0] is a


@pytest.mark.parametrize("query", ['hồ sơ', 'Tìm "tài liệu"', 'Tài liệu này là gì', 'So sánh tài liệu'])
def test_control_matches_candidates_consumed_by_hybrid_search(monkeypatch, query):
    """Observe the real guard input, including tied candidates beyond final k."""
    monkeypatch.setenv("RAG_LEXICAL_COVERAGE", "on")
    monkeypatch.setenv("RAG_ADAPTIVE_HYBRID", "on")
    docs = [Document(page_content=f"tài liệu {i}", metadata={"group": i % 3}) for i in range(103)]
    scores = np.zeros(len(docs))
    scores[0], scores[4] = 20, 10
    where = {"group": 1}
    depth = plan_hybrid(query, 5).candidate_k
    observed = []

    def dense(question, k, filter):
        assert (question, k, filter) == (query, depth, where)
        return []

    def capture(ranked, k):
        assert k == 5
        observed.extend(ranked)

    monkeypatch.setattr("src.core.lexical_coverage.protected_lexical_document", capture)
    manager = RetrieverManager(SimpleNamespace(similarity_search_with_score=dense))
    manager._bm25, manager._bm25_docs = object(), docs
    monkeypatch.setattr(manager, "_bm25_scores", lambda q: scores)
    selected = manager.hybrid_search(query, k=5, filter=where)
    assert len(observed) == depth and selected[0] is docs[4]
    for select in bench.SCANS.values():
        bench.check_rows(select(docs, scores, np.argsort(scores)[::-1], depth, where), observed)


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
        rows = bench.single(*args)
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
