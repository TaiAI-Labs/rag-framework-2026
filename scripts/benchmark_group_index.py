"""Isolated 100k integer payload index comparison on fresh, disposable Qdrant services."""
import argparse
from contextlib import contextmanager
import http.client
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

from scripts.benchmark_packed_server import MODE, validate
from scripts.benchmark_retrieval_load import parse_worker_failure, require_ci, worker
from scripts.group_index_probe import ARMS, FIELD, SIZE, GroupProbe, ranking_comparison
from scripts.packed_latency import validate_profile
from scripts.packed_server_state import validate_state
from scripts.qdrant_transport_diagnostics import transport_metadata

IMAGE = "qdrant/qdrant@sha256:688a2aad51c5d5321b475f797ba54d706c712988b80a20d4a56bc70b321f3649"


def order(replica):
    # Each engine gets two within-host pairs in reverse order. Mirror the other host.
    if replica not in (1, 2):
        raise ValueError("Invalid replica")
    engines = ("compact", "packed") if replica == 1 else ("packed", "compact")
    arms = ARMS if replica == 1 else ARMS[::-1]
    return [(engine, arm) for engine in engines for arm in (*arms, *arms[::-1])]


def require_isolation():
    require_ci()
    if (platform.system() != "Linux" or os.getenv("RAG_PAIRED_CPU") != "1"
            or transport_metadata()["mode"] != "default" or os.getenv("QDRANT_URL")):
        raise RuntimeError("Requires isolated Linux CI, loopback and default transport")


@contextmanager
def fresh_server():
    require_isolation()
    cid = subprocess.check_output([
        "docker", "run", "--detach", "--rm", "--pull=never",
        "--publish", "127.0.0.1:6333:6333", IMAGE,
    ], text=True, timeout=60).strip()
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("Invalid service ID")
    try:
        # Startup readiness only. No benchmark request is retried.
        for _ in range(30):
            conn = http.client.HTTPConnection("127.0.0.1", 6333, timeout=1)
            try:
                conn.request("GET", "/readyz")
                if conn.getresponse().status == 200:
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(1)
        else:
            raise RuntimeError("Service startup failed")
        yield cid
    finally:
        subprocess.run(["docker", "stop", cid], check=True, timeout=45, stdout=subprocess.DEVNULL)


def validate_arm(row, engine, arm):
    validate(row, engine, SIZE)
    validate_profile(row["latency"])
    validate_state(row["server_state"])
    payload = row["payload"]
    cost = payload["create_seconds"]
    if (payload["field"] != FIELD or payload["arm"] != arm
            or payload["filtered_counts"] != [1000, 1000, 1000, 0]
            or type(cost) not in (int, float) or not math.isfinite(cost)
            or (cost != 0 if arm == "absent" else cost <= 0)):
        raise ValueError("Wrong payload setup")
    samples = row["server_state"]["samples"]
    peak = 0
    for mem in [payload["empty_bytes"], *(s["memory_bytes"] for s in samples)]:
        if (set(mem) != {"anon", "file", "current", "peak"}
                or any(type(v) is not int or v < 0 for v in mem.values())
                or not 0 < mem["current"] <= mem["peak"] or mem["peak"] < peak):
            raise ValueError("Invalid server memory observation")
        peak = mem["peak"]
    for sample in samples:
        schema = sample["payload_schema"]
        if (schema["type"] != arm or type(schema["points"]) is not int or schema["points"] < 0
                or (arm == "absent" and schema["points"] != 0)):
            raise ValueError("Payload schema changed")
    for sample in samples[2:]:
        if sample["payload_schema"]["points"] != (SIZE if arm == "integer" else 0):
            raise ValueError("Incomplete payload index")
    if any(level["target_recall_at_5"] != 1 for level in row["levels"]):
        raise ValueError("Target recall regression")


def read_metrics(row, index):
    level = row["levels"][index]
    sample = row["server_state"]["samples"][3 + index]
    cpu = sample["cpu"]
    if (not math.isclose(level["throughput_qps"]*level["wall_seconds"], level["queries"])
            or not 0 < level["wall_seconds"] <= cpu["seconds"]):
        raise ValueError("Invalid query duration")
    return {"p95_ms": level["p95_ms"], "qps": level["throughput_qps"],
            "server_cpu_ms": 1000*cpu["qdrant_cores"]*cpu["seconds"]/level["queries"],
            "client_cpu_ms": 1000*level["client_cpu_seconds"]/level["queries"],
            "host_busy_pct": cpu["host_busy_pct"]}


def compare(rows, rankings, replica):
    layout = order(replica)
    for row, (engine, arm) in zip(rows, layout, strict=True):
        validate_arm(row, engine, arm)
    if len(rankings) != len(layout):
        raise ValueError("Missing ranking captures")
    if any(len({r["probe"][phase] for r in rows}) != 1 for phase in ("before", "after")):
        raise ValueError("Different lexical scores")
    result = []
    for i in range(0, len(rows), 2):
        a, b = (i, i+1) if layout[i][1] == "absent" else (i+1, i)
        levels = []
        for j in range(4):
            control, candidate = read_metrics(rows[a], j), read_metrics(rows[b], j)
            levels.append({"workers": rows[a]["levels"][j]["workers"],
                           "ratios": {k: candidate[k]/control[k] for k in
                                      ("p95_ms", "qps", "server_cpu_ms")}})
        result.append({"engine": layout[i][0], "control": a, "indexed": b, "levels": levels,
                       "ranking": ranking_comparison(rankings[a], rankings[b])})
    # Repeatability controls identify changes that also occur without switching schema.
    repeats = [{"engine": layout[i][0], "arm": layout[i][1],
                "ranking": ranking_comparison(rankings[i], rankings[j])}
               for i, j in ((0, 3), (1, 2), (4, 7), (5, 6))]
    return {"paired": result, "same_schema_repeats": repeats,
            "all_ordered_top5_equal": all(p["ranking"]["same_order"] == p["ranking"]["queries"]
                                           for p in result)}


def run(replica, out):
    require_isolation()
    rows, rankings = [], []
    report = {"scope": "paired_synthetic_metadata_group", "replica": replica, "image": IMAGE,
              "sha": os.environ["GITHUB_SHA"], "run": os.environ["GITHUB_RUN_ID"],
              "transport": transport_metadata(), "python": platform.python_version(),
              "reports": rows, "failures": [], "complete": False, "production_approved": False}
    try:
        subprocess.run(["docker", "pull", IMAGE], check=True, timeout=180)
        for engine, arm in order(replica):
            with fresh_server() as cid:
                child = subprocess.run(
                    [sys.executable, "-m", "scripts.benchmark_group_index", "--worker", engine, arm],
                    env={**os.environ, "QDRANT_DIAGNOSTIC_CONTAINER": cid},
                    text=True, capture_output=True, timeout=1200)
                if child.returncode:
                    failure = parse_worker_failure(child.stderr, MODE, SIZE, child.returncode)
                    report["failures"].append({"engine": engine, "arm": arm, **failure})
                    raise RuntimeError("Isolated payload worker failed")
                envelope = json.loads(child.stdout.strip().splitlines()[-1])
                row = envelope["row"]
                rows.append(row)
                rankings.append(envelope["rankings"])
                validate_arm(row, engine, arm)
                print(engine, arm, "20-worker p95 (ms)", row["levels"][-1]["p95_ms"], flush=True)
        report["comparison"] = compare(rows, rankings, replica)
        report["complete"] = True
    except Exception as exc:
        if not report["failures"]:
            report["failures"].append({"reason": type(exc).__name__, "completed": len(rows)})
        raise
    finally:
        out.write_text(json.dumps(report, allow_nan=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replica", type=int, choices=(1, 2))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--worker", nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args()
    require_isolation()
    if args.worker:
        engine, arm = args.worker
        if not re.fullmatch("[0-9a-f]{64}", os.environ.get("QDRANT_DIAGNOSTIC_CONTAINER", "")):
            parser.error("Worker requires an isolated service")
        probe = GroupProbe(arm)
        row = worker(MODE, SIZE, paired_engine=engine, group_probe=probe)
        print(json.dumps({"row": row, "rankings": probe.rankings}, allow_nan=False))
    elif args.out and args.replica:
        run(args.replica, args.out)
    else:
        parser.error("Expected --replica and --out")


if __name__ == "__main__":
    main()
