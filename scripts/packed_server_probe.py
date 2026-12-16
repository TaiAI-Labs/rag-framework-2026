"""Additional measurements after all timed reads in the isolated paired run."""
import hashlib
import time
from pathlib import Path

import numpy as np
from langchain_core.documents import Document

from scripts.process_memory import peak_rss
from scripts.retrieval_resource_profile import parse_rss
from src.core.compact_bm25 import CompactBM25
from src.core.packed_bm25 import PackedBM25
from src.core.retriever import RetrieverManager


def score_digest(retriever, cases):
    digest = hashlib.sha256()
    for question, _, _ in cases:
        for index, tokenize in ((retriever._bm25, retriever._tokenize_for_bm25),
                                (retriever._bm25_folded, retriever._tokenize_folded)):
            scores = index.get_scores(tokenize(question))
            if scores.shape != (len(retriever.documents),) or not np.isfinite(scores).all():
                raise ValueError("Invalid paired score array")
            digest.update(scores.astype("<f8", copy=False).tobytes())
    return digest.hexdigest()


def probe(old, cases, docs, store, manager, client, name):
    # Preserve the original peak through the final read. This separate phase
    # keeps both generations live, intentionally measuring refresh overlap.
    expected = {"compact": CompactBM25, "packed": PackedBM25}[old._bm25_engine]
    if len(cases) != 80:
        raise ValueError("Incomplete score comparison")
    before = score_digest(old, cases)
    extra = Document(page_content="paired refresh record", metadata={"source": "extra", "group": 0})
    start = time.perf_counter()
    store.add_documents([extra], ids=[str(len(docs))])
    write = time.perf_counter() - start
    if client.count(name, exact=True).count != len(docs) + 1:
        raise ValueError("Missing paired write")
    next_docs = [*docs, extra]
    start = time.perf_counter()
    new = RetrieverManager(store, embeddings=manager, documents=next_docs, use_hybrid=True,
                           previous_frequency_cache=old._bm25_frequency_cache)
    refresh = time.perf_counter() - start
    current = parse_rss(Path("/proc/self/status").read_text())
    peak = peak_rss()
    for generation in (old, new):
        if any(type(index) is not expected for index in (generation._bm25, generation._bm25_folded)):
            raise ValueError("Wrong paired index implementation")
    if new._bm25_frequency_stats != {"hits": len(docs), "misses": 1}:
        raise ValueError("Unexpected frequency reuse")
    return {"before": before, "after": score_digest(new, cases),
            "write_seconds": write, "refresh_seconds": refresh,
            "refresh_rss_bytes": current, "refresh_peak_bytes": peak,
            "frequency_cache": new._bm25_frequency_stats}
