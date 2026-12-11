"""Authored synthetic access-log fixtures only."""
from io import BytesIO
import json

import pytest

from scripts.qdrant_server_query_summary import MAX_LINE, summarize

A = "mixed_" + "a" * 32
B = "mixed_" + "b" * 32


def line(collection=A, status=200, seconds="0.100", time="2026-12-10T00:00:01.123456Z"):
    return (f'{time} INFO actix_web::middleware::logger: 172.18.0.1 '
            f'"POST /collections/{collection}/points/query HTTP/1.1" {status} 386 '
            f'"-" "python-client/1.20.0" {seconds}\n').encode()


def test_group_counts_statuses_and_inclusive_slow_cutoff():
    raw = (line(seconds="4.999") + line(seconds="5.0") + line(seconds="6.65")
           + line(B, 503, "1.0"))
    result = summarize(BytesIO(raw))
    a, b = result["groups"]
    assert a["collection"] == A
    assert a["query_count"] == 3 and a["http_status_counts"] == {"200": 3}
    assert a["slow_query_count"] == 2 and a["max_seconds"] == 6.65
    assert b["http_status_counts"] == {"503": 1} and b["slow_query_count"] == 0
    assert not result["client_correlation_verified"] and not result["production_approved"]


def test_never_emits_unrelated_log_content():
    raw = b"private token=example-not-for-output\n" + line("customer-private") + line()
    result = summarize(BytesIO(raw))
    assert len(result["groups"]) == 1
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("raw", [b"", line(seconds="nan"), line(seconds="inf"),
                                 b"x" * (MAX_LINE + 1)])
def test_missing_malformed_and_oversized_fail_closed(raw):
    with pytest.raises(ValueError):
        summarize(BytesIO(raw))


def test_line_and_byte_limits():
    with pytest.raises(ValueError, match="budget"):
        summarize(BytesIO(line() * 2), max_lines=1)
    with pytest.raises(ValueError, match="budget"):
        summarize(BytesIO(line()), max_bytes=1)


def test_collection_count_limit():
    raw = b"".join(line("mixed_" + f"{n:032x}") for n in range(17))
    with pytest.raises(ValueError, match="collections"):
        summarize(BytesIO(raw))


def test_retrieval_family_explicit_isolation_and_default_parity():
    retrieval = "load_test_" + "c" * 32
    raw = line() + line(retrieval, 200, "0.045") + line(retrieval, 503, "5.1")
    assert summarize(BytesIO(raw)) == summarize(BytesIO(line()), family="mixed")
    result = summarize(BytesIO(raw), family="retrieval")
    assert len(result["groups"]) == 1
    group = result["groups"][0]
    assert group["collection"] == retrieval
    assert group["query_count"] == 2 and group["http_status_counts"] == {"200": 1, "503": 1}
    assert group["max_seconds"] == 5.1 and group["slow_query_count"] == 1
    assert A not in json.dumps(result)
    assert not result["client_correlation_verified"] and not result["production_approved"]


@pytest.mark.parametrize("raw", [line(), line("load_test_private"), line("load_test_" + "c"*32, seconds="nan")])
def test_retrieval_missing_or_malformed_fails_closed(raw):
    with pytest.raises(ValueError):
        summarize(BytesIO(raw), family="retrieval")


def test_invalid_collection_family_rejected():
    with pytest.raises(ValueError, match="family"):
        summarize(BytesIO(line()), family="anything")
