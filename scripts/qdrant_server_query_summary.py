"""Bounded summary of isolated synthetic Qdrant HTTP query access logs.

Optionally pair numbered synthetic requests with client timings. Do not
persist raw logs, payloads, environment values or arbitrary headers.
"""
import argparse
import json
import math
import re
import sys

from scripts.qdrant_query_trace import (
    COUNTS, ERRORS, MAX_QUERIES, MAX_STAGE_ERRORS, MAX_TRACE_BYTES, MAX_UPSERT_ERRORS,
    MAX_UPSERTS, MODES, PREFIXES, STAGES, UPSERT_COUNTS, trace_path,
)

MAX_LINES = 250_000
MAX_BYTES = 64 * 1024 * 1024
MAX_LINE = 16_384
MAX_GROUPS = 16
SLOW_SECONDS = 5.0
ACCESS = (
    rb'(?P<time>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z)'
    rb'\s+INFO\s+actix_web::middleware::logger:.*?'
    rb'"%s /collections/(?P<collection>%s[a-f0-9]{32})/points%s HTTP/1\.1" '
    rb'(?P<status>[1-5]\d{2}) \d+ "[^"]*" "(?P<agent>[^"]*)" '
    rb'(?P<seconds>\d+(?:\.\d+)?)\s*$'
)
TARGET = rb'"%s /collections/%s[a-f0-9]{32}/points%s HTTP/'
QUERY_PATH = rb"/query"
UPSERT_PATH = rb"(?:\?[^ \x22]*)?"


def _unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field in query trace")
    return obj


def read_traces(family):
    for mode in MODES[family]:
        path = trace_path(family, mode)
        if not path.exists():
            continue  # A failed worker can prevent later modes from starting.
        with path.open("rb") as stream:
            raw = stream.read(MAX_TRACE_BYTES + 1)
        if len(raw) > MAX_TRACE_BYTES:
            raise ValueError("Oversized query trace")
        trace = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(trace, dict) or trace.get("mode") != mode:
            raise ValueError("Wrong query trace mode")
        yield trace


def _valid_errno(value):
    return value is None or (type(value) is int and -(2**31) <= value < 2**31)


def _validate_outcome(row):
    if (type(row["elapsed_us"]) is not int or not 0 <= row["elapsed_us"] < 10**11
            or row["error"] not in (None, *ERRORS) or not _valid_errno(row["errno"])):
        raise ValueError("Invalid client outcome")
    status = row["status"]
    if row["error"] is None:
        if type(status) is not int or not 100 <= status <= 599 or row["errno"] is not None:
            raise ValueError("Invalid client response")
    elif status is not None:
        raise ValueError("Ambiguous client observation")


def _validate_upserts(writes, tagged, overflow):
    fields = {"attempts", "failures", "examples"}
    if tagged:
        fields.update(("connect_started", "with_stage_errors"))
    if (not isinstance(writes, dict) or set(writes) != fields
            or type(writes["attempts"]) is not int or type(writes["failures"]) is not int
            or not 0 <= writes["failures"] <= writes["attempts"] < 2**31
            or not isinstance(writes["examples"], list)
            or len(writes["examples"]) != min(MAX_UPSERT_ERRORS, writes["failures"])):
        raise ValueError("Invalid client upsert counts")
    if tagged:
        if writes["attempts"] > MAX_UPSERTS and not overflow:
            raise ValueError("Missing client upsert overflow")
        tracked = min(writes["attempts"], MAX_UPSERTS)
        for key in ("connect_started", "with_stage_errors", "failures"):
            if type(writes[key]) is not int or not 0 <= writes[key] <= tracked:
                raise ValueError("Invalid client upsert counter")
    ids = set()
    for row in writes["examples"]:
        if (not isinstance(row, dict) or type(row.get("id")) is not int
                or not 1 <= row["id"] <= writes["attempts"] or row["id"] in ids or row.get("status") == 200):
            raise ValueError("Invalid client upsert failure")
        ids.add(row["id"])
        if tagged:
            if row["id"] > MAX_UPSERTS:
                raise ValueError("Invalid client upsert identifier")
            _validate_observation(row, row["id"])
        else:
            if set(row) != {"id", "elapsed_us", "status", "error", "errno"}:
                raise ValueError("Invalid client upsert failure")
            _validate_outcome(row)
    if tagged and (sum(r["connect_started"] for r in writes["examples"]) > writes["connect_started"]
                   or sum(bool(r["stage_errors"]) for r in writes["examples"]) > writes["with_stage_errors"]):
        raise ValueError("Inconsistent client upsert counters")


def _validate_observation(row, expected_id):
    if (not isinstance(row, dict) or set(row) != {
            "id", "connect_started", "stage_errors", "error", "errno", "status", "elapsed_us",
            "started_unix_us", "headers_start_us", "headers_wait_us"}
            or type(row["id"]) is not int or row["id"] != expected_id
            or type(row["connect_started"]) is not bool
            or type(row["started_unix_us"]) is not int or not 0 < row["started_unix_us"] < 10**17
            or not isinstance(row["stage_errors"], list) or len(row["stage_errors"]) > MAX_STAGE_ERRORS):
        raise ValueError("Invalid client observation")
    _validate_outcome(row)
    start, wait = row["headers_start_us"], row["headers_wait_us"]
    if ((start is not None and (type(start) is not int or not 0 <= start <= row["elapsed_us"]))
            or (wait is not None and (type(wait) is not int or start is None
                                      or not 0 <= wait <= row["elapsed_us"] - start))):
        raise ValueError("Invalid client header timings")
    for event in row["stage_errors"]:
        if (not isinstance(event, dict) or set(event) != {"stage", "error", "errno"}
                or event["stage"] not in STAGES or event["error"] not in ERRORS
                or not _valid_errno(event["errno"])):
            raise ValueError("Invalid client trace event")


def _match_upserts(family, client, logged):
    """Join bounded write IDs. A log status cannot establish durability or client receipt."""
    responses = logged.get("responses", {})
    seen = logged.get("count", 0)
    attempts = client["attempts"]
    matched = sum(number <= attempts for number in responses)
    examples = [{"client": row, "server": responses.get(row["id"])} for row in client["examples"]]
    return {
        "server_upserts": seen, "matched": matched, "server_only": seen - matched,
        "client_only": attempts - matched, "http_status_counts": logged.get("statuses", {}),
        "slow_upsert_count": logged.get("slow", 0), "max_seconds": logged.get("max_seconds"),
        "examples": examples,
        "complete": (matched == seen == attempts == UPSERT_COUNTS[family]
                     and logged.get("statuses") == {"200": seen}
                     and not client["failures"] and not client["with_stage_errors"]),
    }


def _correlate(family, traces, groups, server, writes):
    """Join on the exact collection and sequence. Never infer missing IDs from log order."""
    results = []
    modes, collections = set(), set()
    schema = None
    for trace in traces:
        if (not isinstance(trace, dict)
                or set(trace) != {"schema", "mode", "collection", "overflow", "queries", "upserts"}
                or type(trace["schema"]) is not int or trace["schema"] not in (3, 4)
                or (schema is not None and trace["schema"] != schema)
                or trace.get("mode") not in MODES[family] or trace["mode"] in modes
                or not isinstance(trace.get("collection"), str)
                or not re.fullmatch(PREFIXES[family] + r"[a-f0-9]{32}", trace["collection"])
                or trace["collection"] in collections or type(trace.get("overflow")) is not bool
                or not isinstance(trace.get("queries"), list) or len(trace["queries"]) > MAX_QUERIES):
            raise ValueError("Invalid or duplicate client trace")
        name, rows = trace["collection"], trace["queries"]
        schema = trace["schema"]
        _validate_upserts(trace["upserts"], schema == 4, trace["overflow"])
        modes.add(trace["mode"])
        collections.add(name)
        seen = groups.get(name, {}).get("query_count", 0)
        matched = failed = conflicts = stage_failures = 0
        examples = []
        for i, row in enumerate(rows, 1):
            _validate_observation(row, i)
            response = server.get((name, i))
            matched += int(response is not None)
            mismatch = response is not None and row["status"] not in (None, response["status"])
            conflicts += int(mismatch)
            problem = row["error"] is not None or row["status"] != 200
            failed += int(problem)
            stage_failures += int(bool(row["stage_errors"]))
            if (problem or row["stage_errors"] or mismatch or response is None) and len(examples) < 32:
                examples.append({"client": row, "server": response})
        results.append({
            "mode": trace["mode"], "collection": name, "client_queries": len(rows),
            "server_queries": seen, "matched": matched, "client_only": len(rows) - matched,
            "server_only": seen - matched, "status_conflicts": conflicts,
            "connect_started": sum(row["connect_started"] for row in rows),
            "queries_with_stage_errors": stage_failures, "client_upserts": trace["upserts"],
            "client_failures": failed, "overflow": trace["overflow"], "examples": examples,
            "complete": (matched == len(rows) == seen == COUNTS[family]
                         and not trace["overflow"] and not conflicts and not failed and not stage_failures
                         and not trace["upserts"]["failures"]),
        })
        if schema == 4:
            match = _match_upserts(family, trace["upserts"], writes.get(name, {}))
            results[-1]["upsert_correlation"] = match
            results[-1]["complete"] &= match["complete"]
    observed = set(groups) | (set(writes) if schema == 4 else set())
    verified = (modes == set(MODES[family]) and collections == observed
                and all(row["complete"] for row in results))
    return {"schema": f"qdrant-server-query-summary-v{schema or 3}",
            "correlation": results, "client_correlation_verified": verified,
            "unobserved_collections": len(observed - collections),
            "missing_modes": sorted(set(MODES[family]) - modes)}


def summarize(stream, *, max_lines=MAX_LINES, max_bytes=MAX_BYTES, family="mixed", traces=None):
    if family not in PREFIXES:
        raise ValueError("Invalid synthetic collection family")
    prefix = PREFIXES[family].encode("ascii")
    query = re.compile(ACCESS % (b"POST", prefix, QUERY_PATH))
    target = re.compile(TARGET % (b"POST", prefix, QUERY_PATH))
    upsert = re.compile(ACCESS % (b"PUT", prefix, UPSERT_PATH))
    write_target = re.compile(TARGET % (b"PUT", prefix, UPSERT_PATH))
    groups = {}
    server = {}
    writes = {}
    collections = set()
    bytes_read = lines_read = 0
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            break
        lines_read += 1
        bytes_read += len(line)
        if len(line) > MAX_LINE or lines_read > max_lines or bytes_read > max_bytes:
            raise ValueError("Server log exceeds diagnostic budget")
        write = traces is not None and write_target.search(line) is not None
        if not write and not target.search(line):
            continue
        match = (upsert if write else query).search(line)
        if match is None:
            raise ValueError("Malformed synthetic query access log")
        seconds = float(match["seconds"])
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Invalid server query duration")
        collection = match["collection"].decode("ascii")
        collections.add(collection)
        if len(collections) > MAX_GROUPS:
            raise ValueError("Too many synthetic collections")
        timestamp = match["time"].decode("ascii")
        status = match["status"].decode("ascii")
        if write:
            row = writes.setdefault(collection, {"responses": {}, "count": 0, "statuses": {},
                                                 "slow": 0, "max_seconds": 0.0})
            row["count"] += 1
            row["statuses"][status] = row["statuses"].get(status, 0) + 1
            row["slow"] += int(seconds >= SLOW_SECONDS)
            row["max_seconds"] = max(row["max_seconds"], seconds)
            tag = re.fullmatch(rb"rag-upsert/([1-9]\d{0,3})", match["agent"])
            if tag:
                number = int(tag[1])
                if number in row["responses"] or number > MAX_UPSERTS:
                    raise ValueError("Duplicate or invalid server upsert identifier")
                row["responses"][number] = {"status": int(status), "seconds": seconds, "logged_utc": timestamp}
            continue
        if traces is not None:
            tag = re.fullmatch(rb"rag-probe/([1-9]\d{0,2})", match["agent"])
            if tag:
                key = collection, int(tag[1])
                if key in server or key[1] > MAX_QUERIES:
                    raise ValueError("Duplicate or invalid server query identifier")
                server[key] = {"status": int(status), "seconds": seconds, "logged_utc": timestamp}
        if collection not in groups:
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
    result = {"schema": "qdrant-server-query-summary-v1",
              "scope": "isolated_synthetic_access_logs",
              "slow_seconds": SLOW_SECONDS, "groups": list(groups.values()),
              "client_correlation_verified": False, "production_approved": False}
    if traces is not None:
        result.update(_correlate(family, traces, groups, server, writes))
    if not groups and not result.get("correlation"):
        raise ValueError("No synthetic query access logs or client traces found")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--family", choices=("mixed", "retrieval"), default="mixed")
    cli.add_argument("--correlate", action="store_true")
    args = cli.parse_args()
    try:
        traces = read_traces(args.family) if args.correlate else None
        result = summarize(sys.stdin.buffer, family=args.family, traces=traces)
    except (ValueError, OSError, OverflowError, RecursionError):
        print("Server query diagnostic unavailable or invalid", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, allow_nan=False)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
