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

## How to inspect a mixed v7 trace

The [isolated 100k workflow](../.github/workflows/qdrant-optimization-transport.yml)
sets `RAG_BENCHMARK_QUERY_TRACE=mixed` and `RAG_BENCHMARK_CONNECTION_TRACE=mixed`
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
   close leaves other causes open. The probe observes the client pool only.
4. When two observed queries have consecutive request numbers on the
   same connection, the example includes the previous query ID and
   `previous_body_to_send_ns`. This interval includes any client scheduling
   delay after the preceding response body completed. An intervening
   journal, write or administrative request leaves the predecessor unknown.
5. For a matched error, `approx_header_end_minus_log_us` estimates the
   end of the client's header wait minus the UTC access log timestamp.
   Positive values put the log earlier. Different host clocks, scheduling
   and buffering affect this estimate. Neither an access log nor the
   estimate identifies the time a socket was written. A missing server
   entry or header wait yields null.

The connection observer supports the synchronous HTTP/1.1 pool in httpcore
1.0.9. It retains up to 4,096 connection IDs per mixed mode, including
connections closed during ingest. Each mode must cover all 420 queries in
the five cycles, with complete response bodies and no active pool closes.
An unknown pool, missing task or incomplete match prevents verification.
Old v3–v6 archives retain their original rules. The collector rejects
mixed trace versions. No bodies, original headers or socket descriptors
are copied into the report.

Run the offline regression checks with the project's test and Qdrant dependencies.

```sh
python -m pytest -q tests/test_qdrant_mixed_connection_trace.py tests/test_qdrant_connection_trace.py \
  tests/test_qdrant_query_trace.py tests/test_qdrant_server_query_summary.py tests/test_mixed_phase_profiler.py
```

## Original experiment design

The previous transport workflow covers retrieval, ordinary mixed and sustained legacy/guarded workload, not the failing guarded/optimized A/B. This new workflow runs the same accepted transaction benchmark command for each transport setting: 100000 documents, 5 cycles, 8 workers, 80 readers per cycle, original refresh and latency thresholds, original integrity checks. Both arms use pinned Qdrant service and compatibility checks inherited from transaction acceptance.

The only experimental variable in code is existing CI-only HTTP connection reuse. Independent hosted runners may differ; resource sampling adds overhead. Do not interpret a single successful pair as a root cause, transport superiority, or production reliability. The wrapper preserves exit code and never retries a failed operation. Both arms continue independently via fail-fast false. Resource samples are capped at 120 and contain only CPU, memory, block I/O and process counts; no request payloads, credentials or environment dump. Existing failure probe records collection state and cycle ledger. Missing samples are diagnostic gaps, not a gate waiver. No runtime or transport default change.

Inspect benchmark.json, exit-status.txt and resources.tsv from both artifacts. Retain original failure artifact and compare timings and failure phases; if inconclusive, use controlled matched-host repetitions under identical workload only as needed. No merge of production transport changes or closure of Issue #15 on this evidence alone.

## Server-side query latency evidence and targeted extension — 2026-12-10

Original failed job 148499516337 (run 48358859192) server access log: first synthetic mixed collection 420 query responses, all 200, maximum 3.546164 s, none >=5 s. Second collection 84 query responses, all 200, eight >=5 s, maximum 6.650555 s. Client ledger recorded eight ReadTimeouts in optimized cycle 0, 5468.81–5748.52 ms; read lock hold p95 5666.60 ms and write lock wait p95 5022.41 ms. Collection snapshot after failure was green, 100000 points, 80000 indexed vectors. Same-head retry job 148841371364: two collections each 420 responses, all 200, none >=5 s, maxima 1.437080/1.523033 s; optimized read hold p95 1556.72 ms, write wait p95 1237.65 ms. Query totals include verification, not just reads. Counts and durations corroborate a server-side slow-query episode, but lack per-request correlation and synchronized resource/indexing evidence; neither lock causality nor connection reuse nor optimizer root cause is established. Green status does not prove complete indexing or absence of transient contention.

Extend the existing synthetic-only 100k diagnostic wrapper to summarize bounded Docker access logs after the workload into server-query-summary.json, recording collection-level query count, HTTP statuses, duration extrema and >=5 s count. Random synthetic collection identifiers and timestamps only; never retain raw log lines, source, payloads or credentials. Exact transport/workload/thresholds, retry semantics and benchmark exit status remain unchanged. A separate collector status file records diagnostics failure without disguising benchmark failure. Missing or incomplete server log evidence is not a gate waiver. The 5 s cutoff is descriptive, not a new acceptance threshold; HTTP 200 at server does not prove client received a response. Do not map groups to modes or individual timeouts without corroboration. The diagnostic runs on GitHub-hosted only. No production fix or default transport change; retain Issue #15 and original failure artifacts.
