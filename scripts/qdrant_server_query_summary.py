"""Bounded summary of isolated synthetic Qdrant HTTP query access logs.

Optionally pair numbered synthetic requests with client timings. Do not
persist raw logs, payloads, environment values or arbitrary headers.
"""
import argparse
from collections import Counter, defaultdict
from itertools import islice
import json
import math
import re
import sys

from scripts.qdrant_connection_trace import MAX_CONNECTIONS
from scripts.qdrant_query_trace import (
    COUNTS, ERRORS, JOURNAL_COUNTS, MAX_POINT_CALLS, MAX_POINT_ERRORS, MAX_QUERIES,
    MAX_STAGE_ERRORS, MAX_TRACE_BYTES, MODES, PREFIXES, STAGES, UPSERT_COUNTS, trace_path,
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
PARAMETERS = rb"(?:\?[^ \x22]*)?"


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


def _validate_point_calls(calls, tagged, overflow):
    fields = {"attempts", "failures", "examples"}
    if tagged:
        fields.update(("connect_started", "with_stage_errors"))
    if (not isinstance(calls, dict) or set(calls) != fields
            or type(calls["attempts"]) is not int or type(calls["failures"]) is not int
            or not 0 <= calls["failures"] <= calls["attempts"] < 2**31
            or not isinstance(calls["examples"], list)
            or len(calls["examples"]) != min(MAX_POINT_ERRORS, calls["failures"])):
        raise ValueError("Invalid client point call counts")
    if tagged:
        if calls["attempts"] > MAX_POINT_CALLS and not overflow:
            raise ValueError("Missing client point call overflow")
        tracked = min(calls["attempts"], MAX_POINT_CALLS)
        for key in ("connect_started", "with_stage_errors", "failures"):
            if type(calls[key]) is not int or not 0 <= calls[key] <= tracked:
                raise ValueError("Invalid client point call counter")
    ids = set()
    for row in calls["examples"]:
        if (not isinstance(row, dict) or type(row.get("id")) is not int
                or not 1 <= row["id"] <= calls["attempts"] or row["id"] in ids or row.get("status") == 200):
            raise ValueError("Invalid client point call failure")
        ids.add(row["id"])
        if tagged:
            if row["id"] > MAX_POINT_CALLS:
                raise ValueError("Invalid client point call identifier")
            _validate_observation(row, row["id"])
        else:
            if set(row) != {"id", "elapsed_us", "status", "error", "errno"}:
                raise ValueError("Invalid client point call failure")
            _validate_outcome(row)
    if tagged and (sum(r["connect_started"] for r in calls["examples"]) > calls["connect_started"]
                   or sum(bool(r["stage_errors"]) for r in calls["examples"]) > calls["with_stage_errors"]):
        raise ValueError("Inconsistent client point call counters")


def _validate_observation(row, expected_id, *, connection=False):
    fields = {"id", "connect_started", "stage_errors", "error", "errno", "status", "elapsed_us",
              "started_unix_us", "headers_start_us", "headers_wait_us"}
    if connection:
        fields.add("connection")
    if (not isinstance(row, dict) or set(row) != fields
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


def _valid_elapsed_ns(value):
    return type(value) is int and 0 <= value < 10**14


def _validate_connection(row):
    item = row["connection"]
    if not isinstance(item, dict) or set(item) != {
            "workers", "route", "id", "request_no", "send_ns", "headers_failed_ns", "pool_close"}:
        raise ValueError("Invalid connection observation")
    failed = item["headers_failed_ns"]
    header_error = any(e["stage"] == "http11.receive_response_headers" for e in row["stage_errors"])
    if (failed is not None) != header_error or (header_error and not _valid_elapsed_ns(failed)):
        raise ValueError("Invalid connection failure timing")
    key, number, sent = item["id"], item["request_no"], item["send_ns"]
    close = item["pool_close"]
    if key is None and number is None and sent is None and close is None:
        return  # No accepted send, e.g. a failed TCP connection.
    if (type(key) is not int or not 1 <= key <= MAX_CONNECTIONS
            or type(number) is not int or not 1 <= number <= MAX_CONNECTIONS
            or row["connect_started"] != (number == 1)
            or not _valid_elapsed_ns(sent) or (header_error and failed < sent)):
        raise ValueError("Invalid connection request")
    if close is not None and (
            not isinstance(close, dict) or set(close) != {"state", "start_ns", "end_ns"}
            or close["state"] not in ("ACTIVE", "IDLE", "CLOSED")
            or not _valid_elapsed_ns(close["start_ns"]) or not _valid_elapsed_ns(close["end_ns"])
            or close["end_ns"] < close["start_ns"]
            or (close["state"] == "IDLE" and close["start_ns"] < sent)):
        raise ValueError("Invalid connection close")


def _connection_summary(rows, available):
    """Check v6 before copying examples. Concurrent requests may be dispatched out of ID order."""
    if type(available) is not bool:
        raise ValueError("Invalid connection availability")
    levels = (1, 5, 10, 20)
    routes = ("short", "lexical", "balanced", "broad")
    cases = Counter()
    streams = defaultdict(dict)
    active = set()
    accepted = reused = closed = before_error = overlapping = after_error = 0
    blocks = (0, 0, *levels)  # Two 80-query warmup blocks, then one per level.
    in_order = True
    for row in rows:
        _validate_connection(row)
        item = row["connection"]
        workers, route = item["workers"], item["route"]
        if (type(workers) is not int or workers not in (0, *levels)
                or (workers == 0 and route is not None) or (workers and route not in routes)):
            raise ValueError("Invalid connection workload")
        cases[workers, route] += 1
        block = (row["id"] - 1) // 80
        in_order &= block < len(blocks) and workers == blocks[block]
        key, number = item["id"], item["request_no"]
        if key is None:
            continue
        if number in streams[key]:
            raise ValueError("Duplicate connection request")
        streams[key][number] = row
        accepted += 1
        reused += int(number > 1)
        close = item["pool_close"]
        if close is None:
            continue
        closed += 1
        if close["state"] == "ACTIVE":
            active.add(row["id"])
            failed = item["headers_failed_ns"]
            if failed is not None:
                if close["end_ns"] < failed:
                    before_error += 1
                elif failed < close["start_ns"]:
                    after_error += 1
                else:
                    overlapping += 1
    previous = {}
    for requests in streams.values():
        numbers = sorted(requests)
        for first, second in zip(numbers, numbers[1:]):
            a, b = requests[first]["connection"], requests[second]["connection"]
            if a["pool_close"] is not None or a["send_ns"] > b["send_ns"]:
                raise ValueError("Inconsistent connection lifetime")
            if second == first + 1:
                previous[requests[second]["id"]] = requests[first]["id"]
    expected = Counter({(n, r): 20 for n in levels for r in routes})
    expected[0, None] = 160
    return {"available": available, "accepted": accepted, "connections": len(streams),
            "reused": reused, "pool_closes": closed, "active_pool_closes": len(active),
            "active_close_before_header_error": before_error,
            "active_close_overlaps_header_error": overlapping,
            "active_close_after_header_error": after_error,
            "complete": (available and accepted == len(rows) and not active
                         and in_order and cases == expected)}, active, previous


def _match_point_calls(operation, expected, client, logged):
    """Join by endpoint and sequence. HTTP status alone cannot establish durability or receipt."""
    responses = logged.get("responses", {})
    seen = logged.get("count", 0)
    attempts = client["attempts"]
    matched = sum(number <= attempts for number in responses)
    examples = [{"client": row, "server": responses.get(row["id"])} for row in client["examples"]]
    return {
        f"server_{operation}s": seen, "matched": matched, "server_only": seen - matched,
        "client_only": attempts - matched, "http_status_counts": logged.get("statuses", {}),
        f"slow_{operation}_count": logged.get("slow", 0), "max_seconds": logged.get("max_seconds"),
        "examples": examples,
        "complete": (matched == seen == attempts == expected
                     and logged.get("statuses") == {"200": seen}
                     and not client["failures"] and not client["with_stage_errors"]),
    }


def _correlate(family, traces, groups, server, operations):
    """Join on the exact collection and sequence. Never infer missing IDs from log order."""
    results = []
    modes, collections = set(), set()
    schema = None
    for trace in traces:
        fields = {"schema", "mode", "collection", "overflow", "queries", "upserts"}
        if isinstance(trace, dict) and trace.get("schema") == 5 and family == "mixed":
            fields.update(op + "s" for op in JOURNAL_COUNTS)
        if isinstance(trace, dict) and trace.get("schema") == 6 and family == "retrieval":
            fields.add("connection_trace_available")
        if (not isinstance(trace, dict) or set(trace) != fields
                or type(trace["schema"]) is not int or trace["schema"] not in (3, 4, 5, 6)
                or (trace["schema"] == 5 and family != "mixed")
                or (trace["schema"] == 6 and family != "retrieval")
                or (schema is not None and trace["schema"] != schema)
                or trace.get("mode") not in MODES[family] or trace["mode"] in modes
                or not isinstance(trace.get("collection"), str)
                or not re.fullmatch(PREFIXES[family] + r"[a-f0-9]{32}", trace["collection"])
                or trace["collection"] in collections or type(trace.get("overflow")) is not bool
                or not isinstance(trace.get("queries"), list) or len(trace["queries"]) > MAX_QUERIES):
            raise ValueError("Invalid or duplicate client trace")
        name, rows = trace["collection"], trace["queries"]
        schema = trace["schema"]
        modes.add(trace["mode"])
        collections.add(name)
        seen = groups.get(name, {}).get("query_count", 0)
        matched = failed = conflicts = stage_failures = 0
        examples = []
        active = set()
        for i, row in enumerate(rows, 1):
            _validate_observation(row, i, connection=schema == 6)
        if schema == 6:
            connection_stats, active, previous = _connection_summary(rows, trace["connection_trace_available"])
        for i, row in enumerate(rows, 1):
            response = server.get((name, i))
            matched += int(response is not None)
            mismatch = response is not None and row["status"] not in (None, response["status"])
            conflicts += int(mismatch)
            problem = row["error"] is not None or row["status"] != 200
            failed += int(problem)
            stage_failures += int(bool(row["stage_errors"]))
            exceptional = problem or row["stage_errors"] or mismatch or response is None or i in active
            if exceptional and len(examples) < 32:
                example = {"client": row, "server": response}
                if schema == 6:
                    example["previous_query_id"] = previous.get(i)
                examples.append(example)
        results.append({
            "mode": trace["mode"], "collection": name, "client_queries": len(rows),
            "server_queries": seen, "matched": matched, "client_only": len(rows) - matched,
            "server_only": seen - matched, "status_conflicts": conflicts,
            "connect_started": sum(row["connect_started"] for row in rows),
            "queries_with_stage_errors": stage_failures,
            "client_failures": failed, "overflow": trace["overflow"], "examples": examples,
            "complete": (matched == len(rows) == seen == COUNTS[family]
                         and not trace["overflow"] and not conflicts and not failed and not stage_failures),
        })
        expected = {"upsert": UPSERT_COUNTS[family]}
        if schema == 6:
            results[-1]["connections"] = connection_stats
            results[-1]["complete"] &= connection_stats["complete"]
        if schema == 5:
            expected.update(JOURNAL_COUNTS)
        for op, count in expected.items():
            calls = trace[op + "s"]
            _validate_point_calls(calls, schema >= 4, trace["overflow"])
            results[-1][f"client_{op}s"] = calls
            if schema == 3:
                results[-1]["complete"] &= not calls["failures"]
            else:
                match = _match_point_calls(op, count, calls, operations[op].get(name, {}))
                results[-1][op + "_correlation"] = match
                results[-1]["complete"] &= match["complete"]
    observed = set(groups)
    if schema in (4, 5, 6):
        for table in operations.values():
            observed.update(table)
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
    endpoints = {"query": (b"POST", QUERY_PATH)}
    if traces is not None:
        # Bound generators too. Only v5 interprets POST point reads and deletes.
        traces = list(islice(traces, len(MODES[family]) + 1))
        if len(traces) > len(MODES[family]):
            raise ValueError("Too many client traces")
        endpoints["upsert"] = (b"PUT", PARAMETERS)
        if family == "mixed" and any(isinstance(t, dict) and t.get("schema") == 5 for t in traces):
            endpoints.update(retrieve=(b"POST", PARAMETERS), delete=(b"POST", b"/delete" + PARAMETERS))
    patterns = {op: (re.compile(TARGET % (method, prefix, suffix)), re.compile(ACCESS % (method, prefix, suffix)))
                for op, (method, suffix) in endpoints.items()}
    groups = {}
    server = {}
    operations = {op: {} for op in endpoints if op != "query"}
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
        for operation, (target, access) in patterns.items():
            if target.search(line):
                break
        else:
            continue
        match = access.search(line)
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
        if operation != "query":
            row = operations[operation].setdefault(collection, {
                "responses": {}, "count": 0, "statuses": {}, "slow": 0, "max_seconds": 0.0,
            })
            row["count"] += 1
            row["statuses"][status] = row["statuses"].get(status, 0) + 1
            row["slow"] += int(seconds >= SLOW_SECONDS)
            row["max_seconds"] = max(row["max_seconds"], seconds)
            tag = re.fullmatch(rb"rag-" + operation.encode("ascii") + rb"/([1-9]\d{0,3})", match["agent"])
            if tag:
                number = int(tag[1])
                if number in row["responses"] or number > MAX_POINT_CALLS:
                    raise ValueError("Duplicate or invalid server point call identifier")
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
        result.update(_correlate(family, traces, groups, server, operations))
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
