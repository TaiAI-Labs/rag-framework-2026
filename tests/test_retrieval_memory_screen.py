from copy import deepcopy

import pytest

from scripts.benchmark_retrieval_memory import (
    ARMS, PHASES, SIZE, alpha, cases, corpus_text, evaluate, parse_current_rss, require_ci,
)


def reports():
    return {arm: {"arm": arm, "documents": SIZE, "engine": engine, "cached": cached,
                  "lexical_queries": 80, "lexical_top1_hits": 80,
                  "frequency_cache_entries": SIZE if engine == "compact" else 0,
                  "samples": [{"phase": phase, "current_rss_bytes": 100 + i,
                               "peak_rss_bytes": 200 + i, "elapsed_seconds": i}
                              for i, phase in enumerate(PHASES)],
                  "document_cache": {"requests": SIZE, "hits": 0, "misses": SIZE,
                                     "batch_duplicates": 0, "entries": 4096,
                                     "accounted_bytes": 3215360} if cached else None}
            for arm, (engine, cached) in ARMS.items()}


def test_fixed_workload():
    assert corpus_text(0) == "mahoso000000 tai lieu nghien cuu nhom 0 phan loai hosoaaaaa"
    assert len({alpha(i) for i in range(SIZE)}) == SIZE
    rows = list(cases(SIZE))
    assert len(rows) == 80 and len({row[1] for row in rows}) == 80
    assert all(alpha(i) in question and group == i % 100 for question, i, group in rows)


def test_parse_linux_rss():
    assert parse_current_rss("Name: python\nVmRSS: 123 kB\n") == 125952


@pytest.mark.parametrize("status", ["", "VmRSS: 0 kB", "VmRSS: 2 MB", "VmRSS: -1 kB",
                                    "VmRSS: 1 kB\nVmRSS: 2 kB"])
def test_bad_rss(status):
    with pytest.raises(ValueError):
        parse_current_rss(status)


def test_report_never_promotes():
    rows = reports()
    assert evaluate(rows)["lexical_coverage_passed"] is True
    assert evaluate(rows)["production_approved"] is False
    rows["cache_only"]["lexical_top1_hits"] = 79
    assert evaluate(rows)["lexical_coverage_passed"] is False


@pytest.mark.parametrize("field,value", [
    ("current_rss_bytes", 0), ("current_rss_bytes", True),
    ("peak_rss_bytes", 1), ("elapsed_seconds", -1), ("elapsed_seconds", float("nan")),
    ("phase", "unexpected"),
])
def test_invalid_phase_fails_closed(field, value):
    rows = reports()
    rows["baseline"]["samples"][2][field] = value
    with pytest.raises(ValueError):
        evaluate(rows)


@pytest.mark.parametrize("field,value", [("arm", "wrong"), ("engine", "compact"),
                                         ("cached", 0), ("documents", 50000),
                                         ("lexical_queries", 79), ("lexical_top1_hits", True)])
def test_invalid_arm_fails_closed(field, value):
    rows = reports()
    rows["baseline"][field] = value
    with pytest.raises(ValueError):
        evaluate(rows)


def test_missing_arm_and_cache_mismatch():
    rows = reports()
    incomplete = deepcopy(rows)
    del incomplete["compact_only"]
    with pytest.raises(ValueError):
        evaluate(incomplete)
    rows["cache_only"]["document_cache"]["hits"] = 1
    with pytest.raises(ValueError):
        evaluate(rows)


def test_ci_guard(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(RuntimeError):
        require_ci()
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RAG_LOAD_TEST_ISOLATED", "1")
    monkeypatch.delenv("QDRANT_API_KEY", raising=False)
    require_ci()
    monkeypatch.setenv("QDRANT_API_KEY", "synthetic-test-value")
    with pytest.raises(RuntimeError):
        require_ci()
