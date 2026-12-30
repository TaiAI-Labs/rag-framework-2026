# Issue #15 — targeted 100k optimization transport diagnostic

## What failed on 28 December 2026

On [`3707f98`](https://github.com/TaiAI-Labs/rag-framework-2026/commit/3707f981aebb65eb0016261e64431ba41f069f72),
the `retain` experiment lost a response twice. Both failures were
`RemoteProtocolError` during HTTP/1.1 header receipt. Each trace had one
failed query with no TCP connect event and no matching access log entry.
Both runs reported 100,000 points and 80,000 indexed vectors after the
failure. The separate default and `no_keepalive` jobs passed.

| Attempt and job | Artifact | Mode | Cycle | Reader in error ledger | Missing query ID | Header wait | Server IDs in that mode |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| [1](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/52308560513/job/161773043476) | 18054713856 | optimized | 1 | 26 | 118 | 23.729 ms | 167/168 |
| [2](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/52308560513/job/161782523983) | 18056092701 | guarded | 1 | 12 | 98 | 0.073 ms | 167/168 |

Cycle and reader indices start at zero. The first job had already completed
`guarded`. The second stopped before `optimized`. In both cases the benchmark
exited 1, the collector exited 0 and `client_correlation_verified` was false.
The v5 traces lack a direct link from worker to query and connection. Keep
this failure separate from the earlier #15 timeouts and #21 descriptor errors.
These observations do not establish who closed the connection or why.

## What the first hosted v7 run could establish

On `b2e9cef`, [run 52324621202](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/52324621202)
matched all 420 queries per mode on all three transports. No pool close
overlapped an active query. In `retain` artifact `18062228591`, 397 guarded
and 406 optimized queries reused connections. Of these, 761 immediately
followed another observed query. The preceding request for the remaining
42 was unknown, including five reader cases per mode. v7 could see a
client pool close but had no observation of the remote end of a stream.

## How to inspect a mixed v8 trace

The [isolated 100k workflow](../.github/workflows/qdrant-optimization-transport.yml)
sets `RAG_BENCHMARK_QUERY_TRACE=mixed` and `RAG_BENCHMARK_CONNECTION_TRACE=mixed_peer`
only for its benchmark process. The existing v5 journal matching and limits
remain in force. Ordinary transaction benchmarks keep their original transport,
workload, deadlines and quality thresholds.

1. Save the first ZIP, job ID and attempt. Check both exit codes. A later
   attempt may produce a different ZIP with the same name.
2. In `server-query-summary.json`, find the collection and query ID in the
   affected mode. In `queries-<mode>.json`, match `connection.cycle`, `role`
   and `index` to the actual task. The 80 reader indices match the order in
   which tasks were submitted. One writer performs three `upsert_check`
   queries indexed 0 to 2 and a single `delete_check` indexed 0. Query IDs
   reflect client dispatch and can differ from task order.
3. Compare `send_ns`, `headers_start_ns`, `headers_failed_ns`, and the
   `pool_close` interval. Inspect earlier write errors as well. A missing
   close leaves other causes open. Each close is observed at the client pool.
4. On a reused connection, inspect `connection.peer.send` just before
   sending headers and `headers_start` at the start of the response wait.
   `headers_failed` also covers a failed header read on a fresh connection.
   Point operation failure examples use `headers_failed_peer`. The observer
   calls `poll(0)` without consuming any bytes. Under the
   [Linux poll flags](https://man7.org/linux/man-pages/man2/poll.2.html),
   `read_hangup` means the peer closed the stream or shut down its write
   side. `error` and `hangup` take precedence. `readable` after a failure
   does not establish what data arrived. `clear` only applies at the instant
   sampled. A null value means the sample was unavailable or inapplicable.
5. Check `connections.peer` for missing samples, the first stage with a
   read hangup and the number of unknown predecessors. On consecutive
   requests on the same connection, use `previous_query_id` or
   `connection.previous_point` (operation, ID and body completion time).
   Match `previous_server` by collection, endpoint and ID. The interval
   `previous_body_to_send_ns` includes client scheduling delay. An intervening
   untagged call such as a count or scroll leaves the predecessor unknown.
6. For a matched error, `approx_header_end_minus_log_us` estimates the
   end of the client's header wait minus the UTC access log timestamp.
   Positive values put the log earlier. Different host clocks, scheduling
   and buffering affect this estimate. Neither an access log nor the
   estimate identifies the time a socket was written. A missing server
   entry or header wait yields null.

The connection observer supports the synchronous HTTP/1.1 pool in httpcore
1.0.9. It retains up to 4,096 connection IDs per mixed mode, including
connections closed during ingest. Each mode must cover all 420 queries in
the five cycles, with complete response bodies and no active pool closes.
An unknown pool, missing task, missing required reuse sample or incomplete
match prevents verification. A signal alone leaves the benchmark verdict
unchanged. Old v3–v7 archives retain their original rules. The collector rejects
mixed trace versions. No bodies, original headers or socket descriptors
are copied into the report.

Run the offline regression checks with the project's test and Qdrant dependencies.

```sh
python -m pytest -q tests/test_qdrant_mixed_connection_trace.py tests/test_qdrant_connection_trace.py \
  tests/test_qdrant_peer_trace.py \
  tests/test_qdrant_query_trace.py tests/test_qdrant_server_query_summary.py tests/test_mixed_phase_profiler.py
```

## Local timing controls on 29 December 2026

Ten pairs of real HTTP/1.1 queries on a disposable Qdrant 1.20.3 node
used `retain`, Python 3.12, qdrant-client 1.20.0 and httpcore 1.0.9 on
Linux under WSL. Each ordering ran twice, in forward and reverse order.
The harness delayed the second request only. The server chose when to
close the idle stream. No socket close or exception was injected.

| Timing of the second query | First observed read hangup on that query | Outcome |
| --- | --- | --- |
| Immediate or after 4.2 seconds | None | 4 successes on the same connection |
| Selected, then paused until the peer signalled | `send` | 2 header failures |
| Paused after the send sample, before the actual write | `headers_start` | 2 header failures |
| Selected after the peer signalled | Fresh connection, reuse samples inapplicable | 2 successes |

All four failures raised `RemoteProtocolError` with no second query in the
access log and no active pool close. Even a clear send sample can precede
a disconnect. This reproduces a possible failure sequence under controlled
timing. The cause of the two hosted v5 failures remains open.

In a separate local 100k run of `b2e9cef`, `no_keepalive` guarded timed out
while waiting for the response to initial upsert 1,199 on a new connection.
The server logged HTTP 200. Recovery issued 600 deletes and an independent
scan found zero points and no pending journal rows. Both corresponding
`68ae0f3` controls completed. Keep this lost acknowledgement separate
from the two reused-connection cases and preserve the failed trial.

## Original experiment design

The previous transport workflow covers retrieval, ordinary mixed and sustained legacy/guarded workload, not the failing guarded/optimized A/B. This new workflow runs the same accepted transaction benchmark command for each transport setting: 100000 documents, 5 cycles, 8 workers, 80 readers per cycle, original refresh and latency thresholds, original integrity checks. Both arms use pinned Qdrant service and compatibility checks inherited from transaction acceptance.

The only experimental variable in code is existing CI-only HTTP connection reuse. Independent hosted runners may differ; resource sampling adds overhead. Do not interpret a single successful pair as a root cause, transport superiority, or production reliability. The wrapper preserves exit code and never retries a failed operation. Both arms continue independently via fail-fast false. Resource samples are capped at 120 and contain only CPU, memory, block I/O and process counts; no request payloads, credentials or environment dump. Existing failure probe records collection state and cycle ledger. Missing samples are diagnostic gaps, not a gate waiver. No runtime or transport default change.

Inspect benchmark.json, exit-status.txt and resources.tsv from both artifacts. Retain original failure artifact and compare timings and failure phases; if inconclusive, use controlled matched-host repetitions under identical workload only as needed. No merge of production transport changes or closure of Issue #15 on this evidence alone.

## Server-side query latency evidence and targeted extension — 2026-12-10

Original failed job 148499516337 (run 48358859192) server access log: first synthetic mixed collection 420 query responses, all 200, maximum 3.546164 s, none >=5 s. Second collection 84 query responses, all 200, eight >=5 s, maximum 6.650555 s. Client ledger recorded eight ReadTimeouts in optimized cycle 0, 5468.81–5748.52 ms; read lock hold p95 5666.60 ms and write lock wait p95 5022.41 ms. Collection snapshot after failure was green, 100000 points, 80000 indexed vectors. Same-head retry job 148841371364: two collections each 420 responses, all 200, none >=5 s, maxima 1.437080/1.523033 s; optimized read hold p95 1556.72 ms, write wait p95 1237.65 ms. Query totals include verification, not just reads. Counts and durations corroborate a server-side slow-query episode, but lack per-request correlation and synchronized resource/indexing evidence; neither lock causality nor connection reuse nor optimizer root cause is established. Green status does not prove complete indexing or absence of transient contention.

Extend the existing synthetic-only 100k diagnostic wrapper to summarize bounded Docker access logs after the workload into server-query-summary.json, recording collection-level query count, HTTP statuses, duration extrema and >=5 s count. Random synthetic collection identifiers and timestamps only; never retain raw log lines, source, payloads or credentials. Exact transport/workload/thresholds, retry semantics and benchmark exit status remain unchanged. A separate collector status file records diagnostics failure without disguising benchmark failure. Missing or incomplete server log evidence is not a gate waiver. The 5 s cutoff is descriptive, not a new acceptance threshold; HTTP 200 at server does not prove client received a response. Do not map groups to modes or individual timeouts without corroboration. The diagnostic runs on GitHub-hosted only. No production fix or default transport change; retain Issue #15 and original failure artifacts.
