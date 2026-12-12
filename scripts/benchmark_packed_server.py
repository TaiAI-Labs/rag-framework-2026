"""Issue 25. Matched warm reads, then one insert and lexical rebuild per fresh client."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys

from scripts.benchmark_retrieval_load import (
    LEVELS, ROUTES, _recall_hits, parse_worker_failure, require_ci, worker,
)
from scripts.qdrant_transport_diagnostics import benchmark_transport, transport_metadata
from scripts.retrieval_resource_profile import validate_phases

ORDERS = {10000: ("compact", "packed"), 100000: ("compact", "packed", "packed", "compact")}
MODE = "combined_guarded"
MIB = 1024 ** 2


def validate(row, engine, size):
    if (row["engine"] != engine or row["mode"] != MODE or type(row["documents"]) is not int
            or row["documents"] != size or row["embedding"] != "synthetic_hash_64d"
            or row["route_counts"] != dict.fromkeys(ROUTES, 20)
            or row["document_cache"]["entries"] <= 0):
        raise ValueError("Wrong paired workload")
    validate_phases(row["resource_phases"])
    probe = row["probe"]
    if (probe["frequency_cache"] != {"hits": size, "misses": 1}
            or any(not re.fullmatch("[0-9a-f]{64}", probe[k]) for k in ("before", "after"))):
        raise ValueError("Incomplete refresh or invalid score digest")
    if (any(type(n) is not int or n <= 0 for n in (row["peak_client_rss_bytes"],
            probe["refresh_rss_bytes"], probe["refresh_peak_bytes"]))
            or not row["resource_phases"][-1]["peak_rss_bytes"] <= row["peak_client_rss_bytes"]
            <= probe["refresh_peak_bytes"]):
        raise ValueError("Inconsistent peak RSS")
    metrics = [row["lexical_build_seconds"], row["ingest_seconds"],
               probe["write_seconds"], probe["refresh_seconds"]]
    for level, n in zip(row["levels"], LEVELS, strict=True):
        routes = level["by_route"]
        if (type(level["workers"]) is not int or level["workers"] != n
                or type(level["queries"]) is not int or level["queries"] != 80
                or type(level["invalid_results"]) is not int or level["invalid_results"] != 0
                or set(routes) != set(ROUTES)
                or any(type(v["queries"]) is not int or v["queries"] != 20 for v in routes.values())):
            raise ValueError("Invalid query coverage or filtered results")
        hits = [_recall_hits(v["target_recall_at_5"], 20) for v in routes.values()]
        if min(hits) < 16 or sum(hits) != _recall_hits(level["target_recall_at_5"], 80):
            raise ValueError("Guarded recall below floor or inconsistent")
        metrics.extend((level["p95_ms"], level["throughput_qps"]))
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in metrics):
        raise ValueError("Invalid paired timing")


def compare(rows, size):
    for row, engine in zip(rows, ORDERS[size], strict=True):
        validate(row, engine, size)
    pairs = []
    for i in range(0, len(rows), 2):
        a, b = sorted(rows[i:i+2], key=lambda r: r["engine"])
        ratios = []
        for control, packed in zip(a["levels"], b["levels"], strict=True):
            for route in ROUTES:
                x = control["by_route"][route]["target_recall_at_5"]
                y = packed["by_route"][route]["target_recall_at_5"]
                if y < x:
                    raise ValueError("Guarded route recall regressed")
            ratios.append(packed["p95_ms"] / control["p95_ms"])
        pairs.append({"order": [r["engine"] for r in rows[i:i+2]],
                      "p95_ratios": ratios,
                      "peak_saved_bytes": a["peak_client_rss_bytes"] - b["peak_client_rss_bytes"],
                      "build_ratio": b["lexical_build_seconds"] / a["lexical_build_seconds"],
                      "refresh_ratio": b["probe"]["refresh_seconds"] / a["probe"]["refresh_seconds"],
                      "write_ratio": b["probe"]["write_seconds"] / a["probe"]["write_seconds"]})
    if any(len({r["probe"][phase] for r in rows}) != 1 for phase in ("before", "after")):
        raise ValueError("Full lexical scores differ")
    medians = [median(p["p95_ratios"][i] for p in pairs) for i in range(len(LEVELS))]
    perfect = all(v["target_recall_at_5"] == 1 for r in rows for v in r["levels"])
    result = {"pairs": pairs, "levels": LEVELS, "median_p95_ratios": medians,
              "full_recall": perfect, "score_parity": True}
    if size == 100000:
        packed = [r for r in rows if r["engine"] == "packed"]
        result.update(read_peak_target=all(r["peak_client_rss_bytes"] < 900*MIB for r in packed),
                      refresh_peak_target=all(r["probe"]["refresh_peak_bytes"] < 900*MIB for r in packed),
                      p95_target=max(medians) <= 1.10)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=int, choices=ORDERS, required=True)
    parser.add_argument("--worker", choices=("compact", "packed"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    require_ci()
    transport = transport_metadata()
    if transport["mode"] != "default" or platform.system() != "Linux":
        raise RuntimeError("Requires default transport on isolated Linux CI")
    size = args.documents
    if args.worker:
        with benchmark_transport():
            print(json.dumps(worker(MODE, size, paired_engine=args.worker), allow_nan=False))
        return 0
    if not args.out:
        parser.error("--out required")
    rows = []
    result = {"scope": "synthetic_paired_qdrant", "documents": size, "reports": rows,
              "sha": os.environ["GITHUB_SHA"], "run": os.environ["GITHUB_RUN_ID"],
              "transport": transport, "cpu_count": os.cpu_count(), "python": platform.python_version(),
              "failures": [], "passed": False, "production_approved": False}
    try:
        for engine in ORDERS[size]:
            try:
                child = subprocess.run([sys.executable, "-m", "scripts.benchmark_packed_server",
                                        "--documents", str(size), "--worker", engine],
                                       capture_output=True, text=True, timeout=1200)
            except subprocess.TimeoutExpired:
                result["failures"].append({"engine": engine, "reason": "worker_timeout"})
                raise
            if child.returncode:
                failure = parse_worker_failure(child.stderr, MODE, size, child.returncode)
                result["failures"].append({"engine": engine, **failure})
                raise RuntimeError("Paired worker failed")
            row = json.loads(child.stdout.strip().splitlines()[-1])
            rows.append(row)
            print(engine, size, row["peak_client_rss_bytes"], flush=True)
            validate(row, engine, size)
            if size == 100000:
                from scripts.packed_latency import validate_profile
                validate_profile(row["latency"])
                if os.getenv("RAG_PAIRED_CPU") == "1":
                    from scripts.packed_server_state import validate_state
                    validate_state(row["server_state"])
        result["comparison"] = compare(rows, size)
        result["passed"] = True
        print(json.dumps(result["comparison"], allow_nan=False))
    except Exception as exc:
        if not result["failures"]:
            result["failures"].append({"reason": type(exc).__name__, "completed": len(rows)})
        raise
    finally:
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
