"""Read-only Linux cgroup v2 and Qdrant counters for the paired CI diagnostic."""
import math
import os
from pathlib import Path
import re
import subprocess
import time

PHASES = ("ingested", "lexical_built", "warmed", "query_1", "query_5", "query_10", "query_20",
          "profile_1", "profile_2", "profile_3")


def service_group(container):
    if not re.fullmatch("[0-9a-f]{64}", container):
        raise ValueError("Missing isolated service ID")
    pid = subprocess.check_output(
        ["docker", "inspect", "--format", "{{.State.Pid}}", container],
        text=True, timeout=10).strip()
    if not pid.isdecimal() or int(pid) <= 1:
        raise ValueError("Missing service process")
    return group_path(Path(f"/proc/{pid}/cgroup").read_text(), container)


def group_path(contents, container):
    paths = [line[3:] for line in contents.splitlines() if line.startswith("0::/")]
    if len(paths) != 1:
        raise ValueError("Expected unified cgroup")
    relative = Path(paths[0].lstrip("/"))
    if (".." in relative.parts or relative.is_absolute()
            or relative.name not in (container, f"docker-{container}.scope")):
        raise ValueError("Service cgroup mismatch")
    return Path("/sys/fs/cgroup") / relative


def counters(group):
    cpu = {k: int(v) for k, v in (s.split() for s in (group/"cpu.stat").read_text().splitlines())}
    host = Path("/proc/stat").read_text().splitlines()[0].split()
    if host[0] != "cpu" or len(host) < 9:
        raise ValueError("Missing aggregate CPU counters")
    # Linux user/nice already include guest time. Exclude idle, iowait and steal.
    ticks = list(map(int, host[1:9]))
    return {"wall_ns": time.monotonic_ns(), "client_ns": time.process_time_ns(),
            "usage_usec": cpu["usage_usec"], "throttled_usec": cpu.get("throttled_usec"),
            "ticks": sum(ticks), "busy": sum(ticks[:3] + ticks[5:7]), "steal": ticks[7]}


def interval(before, after):
    diff = {k: after[k]-v for k, v in before.items() if v is not None}
    seconds = diff["wall_ns"]/1e9
    if (seconds <= 0 or diff["ticks"] <= 0 or any(x < 0 for x in diff.values())
            or diff["busy"] + diff["steal"] > diff["ticks"]):
        raise ValueError("Inconsistent CPU samples")
    return {"seconds": seconds, "qdrant_cores": diff["usage_usec"]/1e6/seconds,
            "client_cores": diff["client_ns"]/1e9/seconds,
            "host_busy_pct": 100*diff["busy"]/diff["ticks"],
            "host_steal_pct": 100*diff["steal"]/diff["ticks"],
            "throttled_usec": diff.get("throttled_usec")}


def collection_state(client, name, supports_queue):
    info = client.get_collection(name)
    queue = client.get_optimizations(name) if supports_queue else None
    return {"status": str(info.status),
            "optimizer": "ok" if info.optimizer_status == "ok" else "error",
            "indexed": info.indexed_vectors_count, "points": info.points_count,
            "segments": info.segments_count,
            "threshold_kb": info.config.optimizer_config.indexing_threshold,
            "running": len(queue.running) if queue is not None else None,
            "queued": queue.summary.queued_optimizations if queue is not None else None}


class ServerState:
    def __init__(self, client, name):
        self.client, self.name = client, name
        self.group = service_group(os.environ["QDRANT_DIAGNOSTIC_CONTAINER"])
        version = client.info().version
        if not re.fullmatch(r"\d+\.\d+\.\d+", version):
            raise ValueError("Unexpected server version")
        self.supports_queue = tuple(map(int, version.split(".")[:2])) >= (1, 17)
        quota, period = (self.group/"cpu.max").read_text().split()
        self.report = {"version": version, "logical_cpus": os.cpu_count(),
                       "quota_cores": None if quota == "max" else int(quota)/int(period),
                       "samples": []}
        self.begin()

    def begin(self):
        self.last = counters(self.group)

    def sample(self, phase):
        cpu = interval(self.last, counters(self.group))
        state = collection_state(self.client, self.name, self.supports_queue)
        self.report["samples"].append({"phase": phase, "cpu": cpu, "collection": state})
        # Keep the collection metadata requests out of both adjacent intervals.
        self.begin()


def validate_state(report):
    rows = report["samples"]
    if [r["phase"] for r in rows] != list(PHASES) or not report["logical_cpus"]:
        raise ValueError("Incomplete server samples")
    has_queue = tuple(map(int, report["version"].split(".")[:2])) >= (1, 17)
    for row in rows:
        state, cpu = row["collection"], row["cpu"]
        if (state["status"] not in ("green", "yellow", "grey") or state["optimizer"] != "ok"
                or type(state["segments"]) is not int or state["segments"] <= 0
                or any(type(state[k]) is not int or state[k] < 0 for k in ("indexed", "points"))):
            raise ValueError("Invalid collection status")
        for key in ("running", "queued"):
            if (has_queue and (type(state[key]) is not int or state[key] < 0)
                    or not has_queue and state[key] is not None):
                raise ValueError("Invalid optimization counters")
        if (any(type(cpu[k]) not in (float, int) or not math.isfinite(cpu[k]) or cpu[k] < 0
                for k in ("seconds", "qdrant_cores", "client_cores", "host_busy_pct", "host_steal_pct"))
                or cpu["seconds"] == 0 or cpu["host_busy_pct"] + cpu["host_steal_pct"] > 100.000001
                or (row["phase"].startswith(("query_", "profile_")) and cpu["qdrant_cores"] == 0)):
            raise ValueError("Invalid CPU counters")
