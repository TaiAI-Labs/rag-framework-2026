"""Offline sort/filter diagnostic for the 80 synthetic grouped queries.

Run one engine per process. Precompute scores before timing. Keep NumPy's
full descending argsort, including its platform-specific ordering of ties.
Only the metadata scan varies. The application does not import this module.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
from statistics import mean
import struct
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

import numpy as np
from langchain_core.documents import Document

from scripts.benchmark_retrieval_memory import cases, corpus_text
from scripts.packed_server_probe import score_digest
from src.core.adaptive_hybrid import plan_hybrid
from src.core.compact_bm25 import CompactBM25
from src.core.packed_bm25 import PackedBM25
from src.core.retriever import RetrieverManager, _metadata_matches
from src.core.vector_store import metadata_matches


def scan(docs, scores, order, depth, where, matches=_metadata_matches):
    """Original hybrid_search loop, with the current matcher as the control."""
    rows = []
    for i in order:
        doc = docs[i]
        if where and not matches(doc.metadata, where):
            continue
        rows.append((doc, scores[i]))
        if len(rows) == depth:
            break
    return rows


direct = partial(scan, matches=metadata_matches)


def single(docs, scores, order, depth, where):
    """Resolve a single equality once. Read live metadata for every document."""
    if type(where) is not dict or len(where) != 1:
        return direct(docs, scores, order, depth, where)
    key, expected = next(iter(where.items()))
    if isinstance(expected, (list, tuple, set)):
        return direct(docs, scores, order, depth, where)
    rows = []
    for i in order:
        doc = docs[i]
        if (doc.metadata or {}).get(key) != expected:
            continue
        rows.append((doc, scores[i]))
        if len(rows) == depth:
            break
    return rows


SCANS = {"current": scan, "direct": direct, "single": single}
LEVELS = (1, 5, 10, 20)
DEPTHS = {"short": 8, "lexical": 10, "balanced": 10, "broad": 15}


def check_rows(actual, expected):
    """Equal text or equal scores alone cannot establish candidate parity."""
    if len(actual) != len(expected) or any(
        doc is not ref or struct.pack("<d", score) != struct.pack("<d", value)
        for (doc, score), (ref, value) in zip(actual, expected)
    ):
        raise ValueError("Candidate identity, order or score changed")


def prepare(retriever, queries):
    """Build an independent oracle by masking the global permutation."""
    docs = retriever._bm25_docs
    groups = np.array([d.metadata["group"] for d in docs])
    digest = sha256()
    jobs, routes = [], Counter()
    tied = changed = changed_set = changed_leader = examined = 0
    for question, target, group in queries:
        plan = plan_hybrid(question, 5)
        depth = plan.candidate_k
        if depth != DEPTHS[plan.route]:
            raise ValueError("Unexpected candidate depth")
        routes[plan.route] += 1
        scores = retriever._bm25_scores(question)
        if scores.shape != (len(docs),) or not np.isfinite(scores).all():
            raise ValueError("Invalid score array")
        scores.setflags(write=False)
        order = np.argsort(scores)[::-1]
        # This array is only used by the oracle, never in a timed scan.
        positions = np.flatnonzero(groups[order] == group)
        ids = order[positions[:depth]]
        if (len(positions) <= depth or ids[0] != target
                or docs[target].metadata["source"] != f"doc-{target}"):
            raise ValueError("Missing target or insufficient group coverage")
        examined += int(positions[depth-1]) + 1
        tied += int(scores[ids[-1]] == scores[order[positions[depth]]])
        # Sorting the subset can change both membership and order on ties.
        subset = np.flatnonzero(groups == group)
        re_sorted = subset[np.argsort(scores[subset])[::-1][:depth]]
        changed += int(not np.array_equal(ids, re_sorted))
        changed_set += int(set(ids) != set(re_sorted))
        changed_leader += int(ids[0] != re_sorted[0])
        expected = [(docs[i], scores[i]) for i in ids]
        digest.update(struct.pack("<I", depth))
        for i in ids:
            digest.update(struct.pack("<Id", i, scores[i]))
        where = {"group": group}
        for select in SCANS.values():
            check_rows(select(docs, scores, order, depth, where), expected)
        jobs.append((scores, depth, where, expected))
    if routes != dict.fromkeys(DEPTHS, 20):
        raise ValueError("Incomplete query coverage")
    return jobs, {"by_route": dict(routes), "ties_at_cutoff": tied, "examined_per_pass": examined,
                  "subset_sort_mismatches": changed, "subset_set_mismatches": changed_set,
                  "subset_top1_mismatches": changed_leader, "candidate_sha256": digest.hexdigest(),
                  "candidates_per_pass": sum(job[1] for job in jobs)}


def measure(docs, jobs, workers, name):
    """Time the same sort and one scan per query. Verify after all readers join."""
    select = SCANS[name]

    def query(job):
        scores, depth, where, _ = job
        start = perf_counter_ns()
        order = np.argsort(scores)[::-1]
        split = perf_counter_ns()
        rows = select(docs, scores, order, depth, where)
        end = perf_counter_ns()
        return rows, (split - start) / 1e6, (end - split) / 1e6

    cpu = process_time_ns()
    start = perf_counter_ns()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        samples = list(pool.map(query, jobs))
    wall = (perf_counter_ns() - start) / 1e9
    cpu_ms = (process_time_ns() - cpu) / 1e6
    for sample, job in zip(samples, jobs, strict=True):
        check_rows(sample[0], job[3])
    totals = [s + f for _, s, f in samples]
    return {"arm": name, "queries": len(jobs), "wall_s": wall,
            "process_cpu_ms_per_query": cpu_ms / len(jobs),
            "mean_sort_ms": mean(s for _, s, _ in samples),
            "mean_filter_ms": mean(f for _, _, f in samples),
            "mean_ms": mean(totals), "p50_ms": float(np.percentile(totals, 50)),
            "p95_ms": float(np.percentile(totals, 95))}


def run(engine, size):
    """Use both channels for score parity, and the runtime channel for timing."""
    expected = {"compact": CompactBM25, "packed": PackedBM25}[engine]

    def build(documents, cache=None):
        with patch.dict(os.environ, RAG_BM25_ENGINE=engine, RAG_ADAPTIVE_HYBRID="on",
                        RAG_LEXICAL_COVERAGE="on"):
            retriever = RetrieverManager(None, documents=documents, use_hybrid=True,
                                         previous_frequency_cache=cache)
        if any(type(index) is not expected for index in (retriever._bm25, retriever._bm25_folded)):
            raise ValueError("Unexpected lexical engine")
        return retriever

    docs = [Document(page_content=corpus_text(i), metadata={"source": f"doc-{i}", "group": i % 100})
            for i in range(size)]
    queries = list(cases(size))
    current = build(docs)
    before = score_digest(current, queries)
    jobs, checks = prepare(current, queries)
    passes = []
    for workers in LEVELS:
        # Every arm appears twice in each position within the six blocks.
        for repeat, order in enumerate(permutations(SCANS), 1):
            for name in order:
                passes.append({"workers": workers, "repeat": repeat,
                               **measure(current._bm25_docs, jobs, workers, name)})
    del jobs
    extra = Document(page_content="paired refresh record", metadata={"source": "extra", "group": 0})
    updated = build([*docs, extra], current._bm25_frequency_cache)
    if updated._bm25_frequency_stats != {"hits": size, "misses": 1}:
        raise ValueError("Unexpected frequency reuse")
    after = score_digest(updated, queries)
    _, refreshed = prepare(updated, queries)
    if before == after or score_digest(current, queries) != before:
        raise ValueError("Invalid generation or previous generation mutated")
    return {"engine": engine, "documents": size, "before": before, "after": after,
            "coverage": checks, "after_refresh": refreshed, "passes": passes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=int, choices=(10000, 100000), required=True)
    parser.add_argument("--engine", choices=("compact", "packed"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"scope": "offline_bm25_sort_filter", "production_approved": False,
              "complete": False, "python": platform.python_version(), "numpy": np.__version__,
              "platform": platform.system(), "cpus": os.cpu_count()}
    try:
        report.update(run(args.engine, args.documents))
        report["complete"] = True
    finally:
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
