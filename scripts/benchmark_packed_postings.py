"""Offline 10k packed postings smoke, fresh process per arm, no runtime change."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from scripts.benchmark_retrieval_memory import SIZE, cases, corpus_text, require_ci, snapshot


def worker(arm):
    require_ci()
    os.environ["RAG_DISABLE_DOTENV"] = "1"
    os.environ["RAG_BM25_ENGINE"] = "compact"
    os.environ["RAG_LEXICAL_COVERAGE"] = "on"
    os.environ["RAG_ADAPTIVE_HYBRID"] = "off"
    from langchain_core.documents import Document
    from src.core.compact_bm25 import CompactBM25, frequency_corpus
    from src.core.retriever import RetrieverManager
    from scripts.packed_bm25_prototype import PackedBM25

    start = time.perf_counter()
    samples = [snapshot("imports", start)]
    docs = [Document(page_content=corpus_text(i)) for i in range(SIZE)]
    samples.append(snapshot("corpus", start))
    tokenizer = RetrieverManager(None)
    primary, folded, cache, stats = frequency_corpus(
        docs, tokenizer._tokenize_for_bm25, tokenizer._tokenize_folded)
    samples.append(snapshot("frequency", start))
    cls = CompactBM25 if arm == "control" else PackedBM25
    build = time.perf_counter()
    a, b = cls.from_frequencies(primary), cls.from_frequencies(folded)
    build_seconds = time.perf_counter() - build
    del primary, folded
    samples.append(snapshot("lexical_build", start))
    digest = hashlib.sha256()
    hits = 0
    for question, target, group in cases(SIZE):
        p = a.get_scores(tokenizer._tokenize_for_bm25(question))
        f = b.get_scores(tokenizer._tokenize_folded(question))
        for scores in (p, f):
            if scores.shape != (SIZE,) or not np.isfinite(scores).all():
                raise ValueError("Invalid score array")
            digest.update(scores.astype("<f8", copy=False).tobytes())
        indices = np.arange(group, SIZE, 100, dtype=np.intp)
        hits += int(indices[np.argsort(f[indices])[::-1][0]] == target)
    samples.append(snapshot("lexical_queries", start))
    return {"arm": arm, "documents": SIZE, "queries": 80, "lexical_top1_hits": hits,
            "score_arrays": 160, "score_digest": digest.hexdigest(),
            "cache_entries": len(cache), "frequency_stats": stats,
            "posting_payload_bytes": a.posting_buffer_bytes + b.posting_buffer_bytes,
            "build_seconds": build_seconds, "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", choices=("control", "packed"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    require_ci()
    if args.worker:
        print(json.dumps(worker(args.worker), allow_nan=False))
        return 0
    if args.out is None:
        parser.error("--out required")
    rows = {}
    report = {"scope": "offline_synthetic_packed_postings_smoke",
              "reports": rows, "passed": False, "production_approved": False}
    try:
        for arm in ("control", "packed"):
            child = subprocess.run([sys.executable, "-m", "scripts.benchmark_packed_postings",
                                    "--worker", arm], capture_output=True, text=True,
                                   timeout=240, check=True)
            row = json.loads(child.stdout.strip().splitlines()[-1])
            rows[arm] = row
            if (row["arm"] != arm or row["documents"] != SIZE or row["queries"] != 80
                    or row["score_arrays"] != 160 or row["cache_entries"] != SIZE
                    or row["lexical_top1_hits"] != 80
                    or [s["phase"] for s in row["samples"]] !=
                    ["imports", "corpus", "frequency", "lexical_build", "lexical_queries"]):
                raise ValueError("Incomplete smoke coverage")
        report["passed"] = (rows["control"]["score_digest"] == rows["packed"]["score_digest"]
                            and rows["control"]["posting_payload_bytes"] ==
                            rows["packed"]["posting_payload_bytes"])
    finally:
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
