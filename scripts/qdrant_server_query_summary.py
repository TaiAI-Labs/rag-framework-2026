"""Bounded summary of isolated synthetic Qdrant HTTP query access logs.

Not a latency gate or per-request client/server correlation. Do not persist
raw logs, payloads, environment values or arbitrary collection names.
"""
import argparse
import json
import math
import re
import sys

MAX_LINES = 250_000
MAX_BYTES = 64 * 1024 * 1024
MAX_LINE = 16_384
MAX_GROUPS = 16
SLOW_SECONDS = 5.0
QUERY = re.compile(
    rb'(?P<time>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z)'
    rb'\s+INFO\s+actix_web::middleware::logger:.*?'
    rb'"POST /collections/(?P<collection>mixed_[a-f0-9]{32})/points/query HTTP/1\.1" '
    rb'(?P<status>[1-5]\d{2}) \d+ "[^"]*" "[^"]*" '
    rb'(?P<seconds>\d+(?:\.\d+)?)\s*$'
)
TARGET = re.compile(rb'"POST /collections/mixed_[a-f0-9]{32}/points/query HTTP/')


def summarize(stream, *, max_lines=MAX_LINES, max_bytes=MAX_BYTES, family="mixed"):
    if family == "mixed":
        query, target = QUERY, TARGET
    elif family == "retrieval":
        query = re.compile(QUERY.pattern.replace(b"mixed_", b"load_test_"))
        target = re.compile(TARGET.pattern.replace(b"mixed_", b"load_test_"))
    else:
        raise ValueError("Invalid synthetic collection family")
    groups = {}
    bytes_read = lines_read = 0
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            break
        lines_read += 1
        bytes_read += len(line)
        if len(line) > MAX_LINE or lines_read > max_lines or bytes_read > max_bytes:
            raise ValueError("Server log exceeds diagnostic budget")
        if not target.search(line):
            continue
        match = query.search(line)
        if match is None:
            raise ValueError("Malformed synthetic query access log")
        seconds = float(match["seconds"])
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Invalid server query duration")
        collection = match["collection"].decode("ascii")
        timestamp = match["time"].decode("ascii")
        status = match["status"].decode("ascii")
        if collection not in groups:
            if len(groups) >= MAX_GROUPS:
                raise ValueError("Too many synthetic collections")
            groups[collection] = {
                "collection": collection, "query_count": 0,
                "http_status_counts": {}, "slow_query_count": 0,
                "max_seconds": 0.0, "first_logged_utc": timestamp,
                "last_logged_utc": timestamp,
            }
        row = groups[collection]
        row["query_count"] += 1
        counts = row["http_status_counts"]
        counts[status] = counts.get(status, 0) + 1
        row["slow_query_count"] += int(seconds >= SLOW_SECONDS)
        row["max_seconds"] = max(row["max_seconds"], seconds)
        row["last_logged_utc"] = timestamp
    if not groups:
        raise ValueError("No synthetic query access logs found")
    return {"schema": "qdrant-server-query-summary-v1",
            "scope": "isolated_synthetic_access_logs",
            "slow_seconds": SLOW_SECONDS, "groups": list(groups.values()),
            "client_correlation_verified": False, "production_approved": False}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--family", choices=("mixed", "retrieval"), default="mixed")
    args = cli.parse_args()
    try:
        result = summarize(sys.stdin.buffer, family=args.family)
    except (ValueError, OSError, OverflowError):
        print("Server query diagnostic unavailable or invalid", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
