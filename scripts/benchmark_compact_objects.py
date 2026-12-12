"""Read-only retained-object accounting for the existing compact BM25 engine.

Synthetic isolated hosted experiment. Counts and shallow sizes are not a
complete heap census, allocation attribution, or a claim of reclaimable RSS.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

from scripts.benchmark_retrieval_memory import SIZE, cases, corpus_text, require_ci, snapshot


def unique_size(objects):
    """Count each live object identity once; never retain or emit values."""
    seen = set()
    count = size = 0
    for obj in objects:
        key = id(obj)
        if key not in seen:
            seen.add(key)
            count += 1
            size += sys.getsizeof(obj)
    return {"objects": count, "shallow_bytes": size}


def ordered_equal(left, right):
    return len(left) == len(right) and all(
        a == b for a, b in zip(left.items(), right.items())
    )


def frequency_accounting(cache):
    maps = []
    pairs = []
    equivalent = shared = 0
    for pair in cache.values():
        left, right = pair
        pairs.append(pair)
        maps.extend(pair)
        equivalent += int(ordered_equal(left, right))
        shared += int(left is right)
    return {
        "entries": len(cache),
        "ordered_equivalent_pairs": equivalent,
        "already_shared_pairs": shared,
        "cache_mapping_shallow_bytes": sys.getsizeof(cache),
        "pair_objects": unique_size(pairs),
        "frequency_maps": unique_size(maps),
        # This excludes token string and integer objects. It is not the
        # marginal savings from replacing an equivalent row with an alias.
        "map_shallow_excludes_keys_values": True,
    }


def backing_owner(view):
    """Return ultimate retained buffer object, not logical slice length."""
    obj = view
    seen = set()
    while isinstance(obj, (np.ndarray, memoryview)):
        if id(obj) in seen:
            raise ValueError("Cyclic buffer owner")
        seen.add(id(obj))
        parent = obj.base if isinstance(obj, np.ndarray) else obj.obj
        if parent is None:
            break
        obj = parent
    return obj


def posting_accounting(indexes):
    indexes = list({id(index): index for index in indexes}.values())
    views, owners, pairs = [], [], []
    logical = posting_count = 0
    channels = []
    for index in indexes:
        postings = index._postings
        count = 0
        for pair in postings.values():
            ids, freqs = pair
            if (ids.ndim != 1 or freqs.ndim != 1 or ids.shape != freqs.shape
                    or ids.dtype != np.int32 or freqs.dtype != np.int32
                    or ids.flags.writeable or freqs.flags.writeable):
                raise ValueError("Unexpected compact posting representation")
            count += len(ids)
            pairs.append(pair)
            views.extend(pair)
            owners.extend((backing_owner(ids), backing_owner(freqs)))
        if set(postings) != set(index.idf) or count * 8 != index.posting_buffer_bytes:
            raise ValueError("Posting accounting mismatch")
        posting_count += count
        logical += count * 8
        channels.append({
            "vocabulary": len(postings), "postings": count,
            "posting_mapping_shallow_bytes": sys.getsizeof(postings),
            "idf_mapping_shallow_bytes": sys.getsizeof(index.idf),
            "denominator_logical_bytes": index._denominator.nbytes,
        })
    # ndarray getsizeof includes its payload for owning arrays. Owners can
    # overlap views; do not sum these categories into a total.
    return {"distinct_indexes": len(indexes), "indexes": channels,
            "logical_postings": posting_count, "logical_posting_bytes": logical,
            "posting_pairs": unique_size(pairs), "ndarray_views": unique_size(views),
            "backing_owners": unique_size(owners), "categories_not_additive": True}


def run():
    require_ci()
    os.environ["RAG_DISABLE_DOTENV"] = "1"
    os.environ["RAG_BM25_ENGINE"] = "compact"
    os.environ["RAG_ADAPTIVE_HYBRID"] = "off"
    os.environ["RAG_LEXICAL_COVERAGE"] = "on"
    from langchain_core.documents import Document
    from src.core.retriever import RetrieverManager

    start = time.perf_counter()
    samples = [snapshot("imports", start)]
    docs = [Document(page_content=corpus_text(i),
                     metadata={"source": f"doc-{i}", "group": i % 100})
            for i in range(SIZE)]
    samples.append(snapshot("corpus", start))
    retriever = RetrieverManager(None, documents=docs, use_hybrid=True)
    samples.append(snapshot("lexical_build", start))
    hits = 0
    for question, target, group in cases(SIZE):
        scores = retriever._bm25_scores(question)
        if scores.shape != (SIZE,) or not np.isfinite(scores).all():
            raise ValueError("Invalid lexical scores")
        indices = np.arange(group, SIZE, 100, dtype=np.intp)
        hits += int(indices[np.argsort(scores[indices])[::-1][0]] == target)
    samples.append(snapshot("lexical_queries", start))
    frequency = frequency_accounting(retriever._bm25_frequency_cache)
    postings = posting_accounting((retriever._bm25, retriever._bm25_folded))
    # Accounting itself allocates scratch structures; never treat this
    # high-water mark as the uninstrumented lexical build peak.
    samples.append(snapshot("after_accounting", start))
    complete = (frequency["entries"] == SIZE and postings["distinct_indexes"] == 2
                and postings["logical_postings"] > 0 and hits == 80)
    return {"scope": "synthetic_10k_retained_compact_object_screen",
            "documents": SIZE, "lexical_queries": 80, "lexical_top1_hits": hits,
            "samples": samples, "frequency": frequency, "postings": postings,
            "complete": complete, "production_approved": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    require_ci()
    report = {"scope": "synthetic_10k_retained_compact_object_screen",
              "complete": False, "production_approved": False}
    try:
        report = run()
    finally:
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    return int(not report["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
