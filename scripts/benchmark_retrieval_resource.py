"""Single-runner, five-arm 100k synthetic retrieval resource pilot.

Diagnostic only: not a replacement for the original four-mode benchmark.
"""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys

from scripts.benchmark_retrieval_load import (
    LEVELS, ROUTES, _recall_hits, parse_worker_failure, require_ci,
)
from scripts.qdrant_transport_diagnostics import transport_metadata
from scripts.retrieval_resource_profile import ARMS, configuration, validate_phases

SIZE = 100000


def evaluate_profile(reports):
    if set(reports) != set(ARMS):
        raise ValueError("Incomplete resource arms")
    failures = []
    for arm, report in reports.items():
        if (report.get("mode") != "legacy_guarded" or report.get("documents") != SIZE
                or report.get("resource_arm") != arm
                or report.get("resource_configuration") != configuration(arm)):
            raise ValueError("Mismatched resource arm")
        validate_phases(report["resource_phases"])
        levels = report["levels"]
        if [row["workers"] for row in levels] != list(LEVELS):
            raise ValueError("Incomplete resource levels")
        for row in levels:
            if (type(row["workers"]) is not int or type(row["queries"]) is not int
                    or row["queries"] != 80 or set(row["by_route"]) != set(ROUTES)
                    or any(type(route["queries"]) is not int or route["queries"] != 20
                           for route in row["by_route"].values())):
                raise ValueError("Incomplete resource query coverage")
            hits = _recall_hits(row["target_recall_at_5"], 80)
            if hits != sum(_recall_hits(route["target_recall_at_5"], 20)
                           for route in row["by_route"].values()):
                raise ValueError("Inconsistent resource recall")
            invalid = row["invalid_results"]
            if type(invalid) is not int or not 0 <= invalid <= 80:
                raise ValueError("Invalid resource result count")
            for metric in ("p95_ms", "throughput_qps"):
                value = row[metric]
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError("Invalid resource performance metric")
            if invalid:
                failures.append({"arm": arm, "workers": row["workers"], "reason": "invalid results"})
    # Apply existing guarded recall floor and tolerance to every diagnostic arm.
    for arm, report in reports.items():
        for base, row in zip(reports["baseline"]["levels"], report["levels"]):
            for route in ("overall", *ROUTES):
                x = base["target_recall_at_5"] if route == "overall" else base["by_route"][route]["target_recall_at_5"]
                y = row["target_recall_at_5"] if route == "overall" else row["by_route"][route]["target_recall_at_5"]
                if not (0.8 <= x <= 1 and 0.8 <= y <= 1 and y >= x - 0.05 - 1e-9):
                    failures.append({"arm": arm, "workers": row["workers"], "route": route,
                                     "reason": "guarded recall"})
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    require_ci()
    transport = transport_metadata()
    if transport["mode"] != "default" or platform.system() != "Linux":
        raise RuntimeError("Requires default transport and Linux isolated CI")
    reports = {}
    result = {"scope": "synthetic_guarded_resource_pilot", "documents": SIZE,
              "transport": transport, "reports": reports, "passed": False, "failures": [],
              "runner": {"cpu_count": os.cpu_count(), "kernel_release": platform.release(),
                         "python": platform.python_version(),
                         "ram_bytes": os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")}}
    try:
        for arm in ARMS:
            try:
                completed = subprocess.run(
                    [sys.executable, "-m", "scripts.benchmark_retrieval_load", "--documents",
                     str(SIZE), "--worker", "legacy_guarded", "--resource-arm", arm],
                    capture_output=True, text=True, timeout=600)
            except subprocess.TimeoutExpired:
                result["failures"].append({"arm": arm, "reason": "worker_timeout"})
                raise
            if completed.returncode:
                failure = parse_worker_failure(completed.stderr, "legacy_guarded", SIZE,
                                               completed.returncode)
                result["failures"].append({"arm": arm, **failure})
                raise RuntimeError("Resource worker failed")
            reports[arm] = json.loads(completed.stdout.strip().splitlines()[-1])
        result["failures"] = evaluate_profile(reports)
        result["passed"] = not result["failures"]
    finally:
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
