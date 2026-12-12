"""Bounded, synthetic-only client RSS profiling helpers for Issue 25.

Snapshots are taken between phases, never inside timed queries.
Linux VmRSS is instantaneous; ru_maxrss is cumulative, not per-phase peak.
"""
from pathlib import Path
import resource

ARMS = {
    "baseline": ("legacy", False, False),
    "compact_only": ("compact", False, False),
    "adaptive_only": ("legacy", True, False),
    "cache_only": ("legacy", False, True),
    "combined": ("compact", True, True),
}
PHASES = ("start", "corpus_ready", "ingested", "lexical_built", "warmed",
          "query_1", "query_5", "query_10", "query_20")


def configuration(arm):
    engine, adaptive, cache = ARMS[arm]
    return {"bm25_engine": engine, "adaptive": adaptive, "document_cache": cache,
            "guarded": True}


def parse_rss(status):
    rows = [line.split() for line in status.splitlines() if line.startswith("VmRSS:")]
    if (len(rows) != 1 or len(rows[0]) != 3 or rows[0][2] != "kB"
            or not rows[0][1].isascii() or not rows[0][1].isdigit()):
        raise ValueError("Invalid Linux RSS snapshot")
    value = int(rows[0][1]) * 1024
    if value <= 0:
        raise ValueError("Invalid Linux RSS snapshot")
    return value


def snapshot(phase):
    if phase not in PHASES:
        raise ValueError("Unknown resource phase")
    return {"phase": phase,
            "current_rss_bytes": parse_rss(Path("/proc/self/status").read_text()),
            "peak_rss_bytes": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)}


def validate_phases(rows):
    if not isinstance(rows, list) or [row.get("phase") for row in rows] != list(PHASES):
        raise ValueError("Incomplete resource phases")
    previous = 0
    for row in rows:
        current, peak = row.get("current_rss_bytes"), row.get("peak_rss_bytes")
        if (type(current) is not int or type(peak) is not int
                or current <= 0 or peak <= 0 or peak < previous):
            raise ValueError("Invalid resource snapshot")
        # Linux RSS counters are approximate and need not agree exactly.
        previous = peak
