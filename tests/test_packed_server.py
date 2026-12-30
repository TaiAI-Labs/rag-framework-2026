"""Synthetic paired evidence integrity and refresh checks, without server access."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from langchain_core.documents import Document

from scripts.benchmark_packed_server import MIB, ORDERS, compare
from scripts.packed_latency import PHASES as TIMING_PHASES, instrument, profile, summarize, validate_profile
from scripts.benchmark_retrieval_load import LEVELS, ROUTES, require_ci
from scripts.packed_server_probe import probe
from scripts.retrieval_resource_profile import PHASES
from src.core.retriever import RetrieverManager


def reports(size=100000):
    return [{
        "mode": "combined_guarded", "engine": engine, "documents": size,
        "embedding": "synthetic_hash_64d", "route_counts": dict.fromkeys(ROUTES, 20),
        "document_cache": {"entries": 4096}, "peak_client_rss_bytes": 800*MIB,
        "ingest_seconds": 1, "lexical_build_seconds": 1,
        "resource_phases": [{"phase": p, "current_rss_bytes": 50, "peak_rss_bytes": 60}
                            for p in PHASES],
        "probe": {"before": "a"*64, "after": "b"*64, "refresh_seconds": 1, "write_seconds": 1,
                  "refresh_rss_bytes": 950*MIB, "refresh_peak_bytes": 990*MIB,
                  "frequency_cache": {"hits": size, "misses": 1}},
        "levels": [{"workers": n, "queries": 80, "invalid_results": 0, "throughput_qps": 10,
                    "target_recall_at_5": 1, "p95_ms": 100,
                    "by_route": {r: {"queries": 20, "target_recall_at_5": 1} for r in ROUTES}}
                   for n in LEVELS],
    } for engine in ORDERS[size]]


def test_paired_targets_and_order():
    assert "p95_target" not in compare(reports(10000), 10000)
    rows = reports()
    rows[1]["levels"][0]["p95_ms"] = 121
    result = compare(rows, 100000)
    assert result["full_recall"] and result["read_peak_target"]
    assert not result["refresh_peak_target"] and not result["p95_target"]
    assert result["median_p95_ratios"][0] == pytest.approx(1.105)
    assert result["pairs"][1]["order"] == ["packed", "compact"]


@pytest.mark.parametrize("change", [
    lambda r: r.pop(), lambda r: r.reverse() or r.pop(1),
    lambda r: r[1].update(engine="compact"), lambda r: r[1].update(documents=10000),
    lambda r: r[1]["levels"].pop(), lambda r: r[1]["resource_phases"].pop(),
    lambda r: r[1]["levels"][0].update(invalid_results=1),
    lambda r: r[1]["levels"][0].update(queries=True),
    lambda r: r[1]["levels"][0].update(target_recall_at_5=0.9),
    lambda r: r[1]["levels"][0].update(p95_ms=float("nan")),
    lambda r: r[1]["probe"].update(before="c"*64),
    lambda r: r[2]["probe"].update(after="c"*64),
    lambda r: r[2]["probe"].update(refresh_peak_bytes=1),
    lambda r: r[2].update(peak_client_rss_bytes=True),
])
def test_bad_evidence_rejected(change):
    rows = reports()
    change(rows)
    with pytest.raises(ValueError):
        compare(rows, 100000)


def test_does_not_allow_guarded_recall_loss():
    rows = reports(10000)
    row = rows[1]["levels"][0]
    row["target_recall_at_5"] = 79/80
    row["by_route"]["short"]["target_recall_at_5"] = 19/20
    with pytest.raises(ValueError, match="regressed"):
        compare(rows, 10000)


def test_isolation(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(RuntimeError):
        require_ci()


def test_probe_matches_both_generations(monkeypatch):
    docs = [Document(page_content=t) for t in ("Thạch Sanh", "Tấm Cám", "thạch")]
    cases = [("thach", 0, 0), ("Tấm", 1, 1)] * 40
    monkeypatch.setattr("scripts.packed_server_probe.parse_rss", lambda _: 100)
    monkeypatch.setattr("scripts.packed_server_probe.Path", Mock())
    store, client = Mock(), Mock()
    client.count.return_value.count = len(docs) + 1
    scores = []
    for engine in ("compact", "packed"):
        monkeypatch.setenv("RAG_BM25_ENGINE", engine)
        old = RetrieverManager(store, documents=docs, use_hybrid=True)
        data = probe(old, cases, docs, store, None, client, "synthetic")
        scores.append((data["before"], data["after"]))
    assert scores[0] == scores[1] and scores[0][0] != scores[0][1]


def test_interpolate_same_requests_for_all_components():
    data = [{"total": i, "first": i if i % 2 else 0, "second": 0 if i % 2 else i}
            for i in range(80)]
    parts = summarize(list(reversed(data)))["at_total_p95_ms"]
    assert parts == pytest.approx({"total": 75.05, "first": 71.25, "second": 3.8})
    with pytest.raises(ValueError):
        summarize(data[:-1])


def test_latency_per_thread_and_restoration():
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep

    def request(i):
        sleep(0.001)
        return SimpleNamespace(time=i/100000)

    api = SimpleNamespace(query_points=request)
    client = SimpleNamespace(http=SimpleNamespace(search_api=api))
    store = SimpleNamespace(similarity_search_with_score=lambda i: api.query_points(i))
    retriever = SimpleNamespace(vector_store=store, _bm25_scores=lambda i: i)

    def search(i):
        return store.similarity_search_with_score(retriever._bm25_scores(i))

    retriever.hybrid_search = search

    def run_level(r, cases, workers):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            assert [v.time for v in pool.map(r.hybrid_search, cases)] == [i/100000 for i in cases]
        return reports()[0]["levels"][-1]

    rounds = profile(retriever, range(80), client, run_level)
    validate_profile(rounds)
    assert api.query_points is request and retriever.hybrid_search is search
    for item in rounds:
        means = item["timing"]["mean_ms"]
        assert means["server"] == pytest.approx(0.395)
        assert sum(means[k] for k in TIMING_PHASES) == pytest.approx(means["total"])
    with pytest.raises(ValueError):
        validate_profile(rounds[:-1])
    rounds[1]["timing"]["at_total_p95_ms"]["rest"] += 1
    with pytest.raises(ValueError):
        validate_profile(rounds)


@pytest.mark.parametrize("seconds", [-1, float("nan"), None, True])
def test_latency_rejects_invalid_server_time_and_unpatches(seconds):
    def request():
        return SimpleNamespace(time=seconds)

    api = SimpleNamespace(query_points=request)
    client = SimpleNamespace(http=SimpleNamespace(search_api=api))
    store = SimpleNamespace(similarity_search_with_score=lambda: api.query_points())
    r = SimpleNamespace(vector_store=store, _bm25_scores=lambda: 1)
    r.hybrid_search = lambda: r._bm25_scores() and store.similarity_search_with_score()
    with pytest.raises(ValueError, match="response time"), instrument(r, client):
        r.hybrid_search()
    assert api.query_points is request


def test_missing_rest_call_rejected():
    api = SimpleNamespace(query_points=lambda: None)
    store = SimpleNamespace(similarity_search_with_score=lambda: None)
    r = SimpleNamespace(vector_store=store, _bm25_scores=lambda: 1)
    r.hybrid_search = lambda: r._bm25_scores() and store.similarity_search_with_score()
    client = SimpleNamespace(http=SimpleNamespace(search_api=api))
    with pytest.raises(ValueError, match="call order"), instrument(r, client):
        r.hybrid_search()
