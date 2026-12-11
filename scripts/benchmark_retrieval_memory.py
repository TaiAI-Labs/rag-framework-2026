"""Bounded offline synthetic memory screen. No Qdrant or real model.

Fresh process per arm on the same hosted runner; current RSS snapshots and
process high-water marks are not isolated allocator or server measurements.
This is a diagnostic, not replacement of the existing retrieval gate.
"""
import argparse
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

SIZE = 10000
ARMS = {
    "baseline": ("legacy", False),
    "compact_only": ("compact", False),
    "cache_only": ("legacy", True),
    "compact_cache": ("compact", True),
}
PHASES = ("imports", "corpus", "embedding", "lexical_build", "lexical_queries")


def require_ci():
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RAG_LOAD_TEST_ISOLATED") != "1"
            or os.environ.get("QDRANT_API_KEY")):
        raise RuntimeError("Requires isolated synthetic hosted compute")


def alpha(i):
    letters = []
    for _ in range(5):
        letters.append(chr(97 + i % 26))
        i //= 26
    return "hoso" + "".join(letters)


def corpus_text(i):
    return f"mahoso{i:06d} tai lieu nghien cuu nhom {i % 100} phan loai " + alpha(i)


def cases(size):
    for j in range(80):
        i = (j * 7919 + 17) % size
        token = alpha(i)
        question = (token if j % 4 == 0 else f'Tim "{token}"' if j % 4 == 1
                    else f"Tai lieu nghien cuu co {token} la gi" if j % 4 == 2
                    else f"So sanh tai lieu {token} va cac tai lieu khac trong nhom")
        yield question, i, i % 100


def parse_current_rss(status):
    rows = [line.split() for line in status.splitlines() if line.startswith("VmRSS:")]
    if (len(rows) != 1 or len(rows[0]) != 3 or rows[0][2] != "kB"
            or not rows[0][1].isascii() or not rows[0][1].isdigit()
            or int(rows[0][1]) <= 0):
        raise ValueError("Invalid Linux RSS sample")
    return int(rows[0][1]) * 1024


def snapshot(phase, start):
    return {"phase": phase,
            "current_rss_bytes": parse_current_rss(Path("/proc/self/status").read_text()),
            "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
            "elapsed_seconds": time.perf_counter() - start}


def worker(arm):
    require_ci()
    engine, cached = ARMS[arm]
    os.environ["RAG_DISABLE_DOTENV"] = "1"
    os.environ["RAG_BM25_ENGINE"] = engine
    os.environ["RAG_ADAPTIVE_HYBRID"] = "off"
    os.environ["RAG_LEXICAL_COVERAGE"] = "on"
    start = time.perf_counter()
    import numpy as np
    from langchain_core.documents import Document
    from src.core.embeddings import DocumentCachedEmbeddings, QueryCachedEmbeddings
    from src.core.retriever import RetrieverManager
    from tests.fakes import HashEmbeddings

    samples = [snapshot("imports", start)]
    docs = [Document(page_content=corpus_text(i),
                     metadata={"source": f"doc-{i}", "group": i % 100})
            for i in range(SIZE)]
    samples.append(snapshot("corpus", start))
    inner = HashEmbeddings(dim=64)
    wrapped = DocumentCachedEmbeddings(inner) if cached else QueryCachedEmbeddings(inner)
    # Match batch size and text sequence of existing synthetic load. The
    # actual Qdrant store may perform an extra dimension probe; absent here.
    for offset in range(0, SIZE, 512):
        vectors = wrapped.embed_documents([d.page_content for d in docs[offset:offset+512]])
        if len(vectors) != min(512, SIZE-offset) or any(len(v) != 64 for v in vectors):
            raise ValueError("Embedding coverage mismatch")
        del vectors
    samples.append(snapshot("embedding", start))
    retriever = RetrieverManager(None, documents=docs, use_hybrid=True)
    if retriever._bm25 is None or retriever._bm25_folded is None:
        raise ValueError("Lexical indexes missing")
    samples.append(snapshot("lexical_build", start))
    hits = 0
    for question, target, group in cases(SIZE):
        scores = retriever._bm25_scores(question)
        if len(scores) != SIZE or not np.isfinite(scores).all():
            raise ValueError("Invalid lexical score coverage")
        indices = np.arange(group, SIZE, 100, dtype=np.intp)
        best = indices[np.argsort(scores[indices])[::-1][0]]
        hits += int(best == target)
    samples.append(snapshot("lexical_queries", start))
    return {"arm": arm, "documents": SIZE, "engine": engine, "cached": cached,
            "samples": samples, "lexical_queries": 80, "lexical_top1_hits": hits,
            "frequency_cache_entries": len(retriever._bm25_frequency_cache),
            "document_cache": wrapped.document_cache_stats() if cached else None}


def evaluate(rows):
    import math

    if type(rows) is not dict or set(rows) != set(ARMS):
        raise ValueError("Incomplete arm coverage")
    for arm, (engine, cached) in ARMS.items():
        row = rows[arm]
        if (row["arm"] != arm or row["documents"] != SIZE or row["engine"] != engine
                or row["cached"] is not cached or row["lexical_queries"] != 80
                or type(row["lexical_top1_hits"]) is not int
                or not 0 <= row["lexical_top1_hits"] <= 80
                or type(row["frequency_cache_entries"]) is not int
                or not 0 <= row["frequency_cache_entries"] <= SIZE):
            raise ValueError("Invalid arm identity or coverage")
        if [s["phase"] for s in row["samples"]] != list(PHASES):
            raise ValueError("Incomplete phase coverage")
        last_peak, last_time = 0, 0
        for s in row["samples"]:
            current, peak, elapsed = s["current_rss_bytes"], s["peak_rss_bytes"], s["elapsed_seconds"]
            # VmRSS and ru_maxrss use distinct Linux counters; do not impose
            # cross-counter ordering, only validate monotone high-water marks.
            if (type(current) is not int or current <= 0 or type(peak) is not int
                    or peak <= 0 or peak < last_peak or type(elapsed) not in (int, float)
                    or not math.isfinite(elapsed) or elapsed < last_time):
                raise ValueError("Invalid phase measurement")
            last_peak, last_time = peak, elapsed
        cache = row["document_cache"]
        if cached:
            if (type(cache) is not dict or cache.get("requests") != SIZE
                    or cache.get("hits") != 0 or cache.get("misses") != SIZE
                    or cache.get("batch_duplicates") != 0
                    or type(cache.get("entries")) is not int
                    or not 0 < cache["entries"] <= 4096
                    or type(cache.get("accounted_bytes")) is not int
                    or not 0 < cache["accounted_bytes"] <= 64 * 1024 * 1024):
                raise ValueError("Invalid document cache evidence")
        elif cache is not None:
            raise ValueError("Unexpected document cache")
    return {"scope": "offline_synthetic_memory_phase_screen",
            "complete": True, "lexical_coverage_passed": all(r["lexical_top1_hits"] == 80
                                                             for r in rows.values()),
            "production_approved": False, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=ARMS)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    require_ci()
    if args.worker:
        print(json.dumps(worker(args.worker), allow_nan=False))
        return 0
    if args.out is None:
        parser.error("--out required")
    rows = {}
    report = {"scope": "offline_synthetic_memory_phase_screen", "complete": False,
              "lexical_coverage_passed": False, "production_approved": False, "rows": rows}
    try:
        for arm in ARMS:
            completed = subprocess.run(
                [sys.executable, "-m", "scripts.benchmark_retrieval_memory", "--worker", arm],
                capture_output=True, text=True, timeout=240, check=True)
            rows[arm] = json.loads(completed.stdout.strip().splitlines()[-1])
        report = evaluate(rows)
        report["runner"] = {"cpu_count": os.cpu_count(), "python": sys.version.split()[0],
                            "platform": sys.platform}
    finally:
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return int(not report["lexical_coverage_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
