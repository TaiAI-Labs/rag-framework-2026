"""Separate opt-in synthetic timing rounds. Never record queries, payloads or IDs."""
from contextlib import contextmanager
import math
from statistics import mean
from threading import local
from time import perf_counter_ns, thread_time_ns
from unittest.mock import patch

import numpy as np

PHASES = ("planning", "bm25", "sort_filter", "vector_prep", "rest", "vector_finish", "fusion")
ROUNDS = 3


def summarize(samples):
    """Attribute linear P95 using the same two ranked requests for all phases."""
    if len(samples) != 80:
        raise ValueError("Incomplete timing sample")
    ranked = sorted(samples, key=lambda s: s["total"])
    # 0.95 * (80 - 1) = 75.05. Individual phase percentiles do not add up.
    parts = {k: 0.95*ranked[75][k] + 0.05*ranked[76][k] for k in ranked[0]}
    return {
        "requests": len(samples), "at_total_p95_ms": parts,
        "slowest_four_mean_ms": {k: mean(s[k] for s in ranked[-4:]) for k in parts},
        "mean_ms": {k: mean(s[k] for s in ranked) for k in parts},
        "independent_p95_ms": {k: float(np.percentile([s[k] for s in ranked], 95)) for k in parts},
    }


@contextmanager
def instrument(retriever, client):
    """Wrap only the current worker's instances. Calls are synchronous per thread."""
    store = retriever.vector_store
    api = client.http.search_api
    state = local()
    samples = []

    def mark(index):
        if len(state.wall) != index:
            raise ValueError("Unexpected retrieval call order")
        state.wall.append(perf_counter_ns())
        state.cpu.append(thread_time_ns())

    def section(fn, start, end):
        def timed(*args, **kwargs):
            mark(start)
            value = fn(*args, **kwargs)
            mark(end)
            if start == 4:
                seconds = value.time
                if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
                    raise ValueError("Invalid Qdrant response time")
                state.server_ms = 1000 * seconds
            return value
        return timed

    original = retriever.hybrid_search

    def search(*args, **kwargs):
        state.wall, state.cpu = [], []
        mark(0)
        docs = original(*args, **kwargs)
        mark(7)
        durations = {name: (state.wall[i+1]-state.wall[i])/1e6 for i, name in enumerate(PHASES)}
        durations.update(total=(state.wall[-1]-state.wall[0])/1e6,
                         bm25_cpu=(state.cpu[2]-state.cpu[1])/1e6,
                         sort_filter_cpu=(state.cpu[3]-state.cpu[2])/1e6,
                         rest_cpu=(state.cpu[5]-state.cpu[4])/1e6,
                         server=state.server_ms)
        samples.append(durations)
        return docs

    with (patch.object(retriever, "hybrid_search", search),
          patch.object(retriever, "_bm25_scores", section(retriever._bm25_scores, 1, 2)),
          patch.object(store, "similarity_search_with_score",
                       section(store.similarity_search_with_score, 3, 6)),
          patch.object(api, "query_points", section(api.query_points, 4, 5))):
        yield samples


def profile(retriever, cases, client, run_level, monitor=None):
    results = []
    for repeat in range(ROUNDS):
        with instrument(retriever, client) as samples:
            if monitor is not None:
                monitor.begin()
            level = run_level(retriever, cases, 20)
        if monitor is not None:
            monitor.sample(f"profile_{repeat+1}")
        results.append({"level": level, "timing": summarize(samples)})
    return results


def validate_profile(rounds):
    if len(rounds) != ROUNDS:
        raise ValueError("Incomplete latency rounds")
    for item in rounds:
        level, timing = item["level"], item["timing"]
        if (level["workers"] != 20 or level["queries"] != 80 or level["invalid_results"] != 0
                or level["target_recall_at_5"] != 1 or timing["requests"] != 80
                or set(level["by_route"]) != {"short", "lexical", "balanced", "broad"}
                or any(r["queries"] != 20 or r["target_recall_at_5"] != 1
                       for r in level["by_route"].values())):
            raise ValueError("Incomplete latency query coverage")
        for key in ("at_total_p95_ms", "slowest_four_mean_ms", "mean_ms", "independent_p95_ms"):
            record = timing[key]
            if (set(record) != {*PHASES, "total", "server", "bm25_cpu", "sort_filter_cpu", "rest_cpu"}
                    or any(type(x) not in (int, float) or not math.isfinite(x) or x < 0
                           for x in record.values()) or record["total"] <= 0):
                raise ValueError("Invalid latency data")
            if key != "independent_p95_ms" and not math.isclose(
                    sum(record[k] for k in PHASES), record["total"], abs_tol=1e-6):
                raise ValueError("Latency phases do not match total")
        if not math.isclose(timing["at_total_p95_ms"]["total"],
                            timing["independent_p95_ms"]["total"], abs_tol=1e-6):
            raise ValueError("Invalid percentile attribution")
