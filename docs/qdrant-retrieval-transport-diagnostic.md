# Issue #21 — HTTP/1.1 connection lifetimes during 10k retrieval

A local run reproduced the error on 27 December 2026. The HTTP pool began
closing an active connection while a second query was using it. The client
reported `ReadError` with errno 9 during the close. The server logged HTTP 200
for that same query. This establishes the sequence on the local client.
Earlier GitHub runs lack the connection identifiers needed to attribute them.

## What to inspect

The [dedicated retrieval workflow](../.github/workflows/qdrant-retrieval-transport.yml)
uses 10,000 synthetic documents per mode. It runs `legacy`, `combined`,
`legacy_guarded` and `combined_guarded` with 1, 5, 10 and 20 workers.
Each mode issues 157 upserts, 160 diagnostic and warmup queries and 320
measured queries. The [transport comparison](qdrant-transport-stability.md)
covers the default, `no_keepalive` and `retain` arms. A manual run can include
`connection_close`. The separate A/B workload retains its original timing path.

1. Preserve the first artifact, run ID, attempt and job ID. Check both
   `exit-status.txt` and `server-query-collector-status.txt`. The collector
   can successfully describe a failed or incomplete benchmark.
2. Check the mode, worker count, route and exception chain in `benchmark.json`.
   Match `server-query-summary.json` examples to `queries-<mode>.json` using
   the exact collection and query ID. Access log order can differ from send order.
3. For a header failure, compare `connection.headers_failed_ns` with
   `pool_close.start_ns` and `pool_close.end_ns` on the same query. The summary
   counts active closes completed before the error, intervals containing the
   error, and closes begun afterwards separately. Boundaries count as overlap.
   Check all `stage_errors`. An earlier write error can precede a read error.
4. Check `previous_query_id`. It is present as a number only when the preceding
   HTTP/1.1 request number on the very same connection belongs to another
   observed query. A gap can include an untagged request. A server status
   describes the access log. A missing entry leaves server receipt unknown.

## How the v6 trace works

Only the isolated retrieval probe sets both `RAG_BENCHMARK_QUERY_TRACE=retrieval`
and `RAG_BENCHMARK_CONNECTION_TRACE=1`. Existing credential, host and synthetic
collection checks still apply. The [mixed probe](qdrant-optimization-transport-diagnostic.md)
uses v8 with its own opt-in and task labels. Archived v3, v4 and v5
traces retain their original validation rules. A report uses a single version.

The observer targets the disposable client's synchronous HTTP/1.1 pool in
httpcore 1.0.9. It samples the accepted request count at the start of header
sending, after the connection state transition. A rejected assignment does
not get counted as a send. `connection.id` is a per-collection sequence
assigned by object lifetime. `request_no` includes all uses of that connection.
No descriptor, port, payload, original header or exception message is saved.

The observer brackets each pool-initiated close and samples the HTTP/1.1 state
at entry. It records the close only on the corresponding request number.
Response cleanup inside the protocol handler is excluded. A null close means
no matching pool close was observed in scope. The timestamps ending in `_ns`
are monotonic offsets within one mode. They describe method calls and trace
callbacks. They cannot establish kernel packet timing. Worker count zero and
a null route indicate warmup or channel diagnostics.

The observer stops assigning IDs at 1,024 connections. The existing 512-query,
512 KiB per-mode and 32-example limits still apply. An unsupported pool,
ambiguous sample, missing assignment, active pool close, wrong workload
coverage or incomplete client/server join prevents full verification.
Observation adds overhead and can change thread ordering. Keep the original
benchmark exit status, timeout, retries, transport defaults and quality gates.

Run the offline tests with the project test and Qdrant dependencies installed.

```sh
python -m pytest -q tests/test_qdrant_connection_trace.py tests/test_qdrant_query_trace.py \
  tests/test_qdrant_server_query_summary.py tests/test_qdrant_transport_diagnostics.py \
  tests/test_retrieval_load_gate.py
```

## Local findings on 27 December

The loopback fixture used Qdrant 1.20.3, qdrant-client 1.20.0, HTTPX 0.29.0,
httpcore 1.0.9 and langchain-qdrant 1.1.0. Each trial created and removed a
fresh collection. Linux used WSL1 with Python 3.12.16. Windows used Python 3.13.5.
These local trials used the same synthetic cases and `run_level` function as
the hosted benchmark. They cannot establish hosted failure rates.

| Experiment | Observation |
| --- | --- |
| 16 Linux default trials, `combined_guarded`, no imposed ordering | 15 completed. The second trial stopped at 20 workers. All 443 attempted query IDs matched server logs, including the failed query. |
| Four Linux modes per transport, no imposed ordering | 15 of 16 completed. `connection_close` had a first-use header timeout in `combined` at 5 workers. `no_keepalive` reused connections for three successful queries despite the zero idle limit. |
| 16 controlled cases across Linux and Windows | All eight zero-idle cases produced a read error on request two. All eight cases using `retain` or `connection_close` completed. Five additional trials ended before reaching the coordinated pair and remain separate. |

In the unscheduled default failure, query 411 completed on connection 568.
Query 421, route `broad`, was request two on that connection. Header sending
began at 12,411,593,900 ns. The pool sampled `ACTIVE` and began closing at
12,412,180,900 ns. The header failure occurred at 12,412,596,300 ns and the
close returned at 12,414,310,200 ns. The log recorded HTTP 200 in 33.661 ms
for query 421. The local trace resolves these events to one request.

The controlled cases coordinated only the last two reads at 20 workers.
The first response became idle between the pool's idle check and assignment.
The second request then reached either header sending or header reception
before the first thread resumed pool cleanup. No hook closed a socket or
injected an I/O error. In the eight failing cases, four had no server entry
for the second query and four had HTTP 200. The five interrupted controls
included one earlier active close, three timeouts and one connection refusal.

Keep [#15](https://github.com/TaiAI-Labs/rag-framework-2026/issues/15) separate.
The first-use timeouts need server timing evidence. The next hosted observation
for [#21](https://github.com/TaiAI-Labs/rag-framework-2026/issues/21) should
retain the per-query trace from the failing attempt before any rerun.

## First hosted v6 run on 28 December

[Run 52308560542](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/52308560542)
on `3707f98` completed all three transports on the first attempt. Each job
matched 1,920 queries and 628 upserts across four collections. All six exit
codes were zero. The observer found zero active pool closes. The two guarded
modes kept every target in the top five at all four worker levels.

| Transport | Job | Artifact | Queries using an existing connection |
| --- | ---: | ---: | ---: |
| default | 161773043604 | 18056026692 | 1 |
| no_keepalive | 161773043701 | 18056241364 | 1 |
| retain | 161773043320 | 18055687707 | 1,877 |

The two zero-idle observations show why a configured idle limit cannot
establish whether an individual query opened a connection. This sample
does not resolve the previous intermittent failures.

[Run 52324621218](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/52324621218)
on `b2e9cef` matched another 5,760 queries and 1,884 upserts. The observer
recorded one reused query on default, zero on `no_keepalive` and 1,878 on
`retain`. No active pool close occurred in this sample. Keep issue #21 open.

## Historical evidence

On 11 December, [job 149726598245](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/48708795986/job/149726598245)
failed at 20 workers on the broad route in `combined_guarded` after 45.529574 ms.
The original artifact was 16483704100. Job 149735908189 passed on the same
revision with artifact 16486462932, 1,280 measured queries and zero invalid
results. Guarded recall was 1.0. The two guarded modes had 20-worker P95
latencies of 455.325 and 189.492 ms.

On 26 December, [job 160673646844](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/51967216709/job/160673646844)
on `9f73c28` failed with errno 9 after 81.740209 ms. The server logged 1,919
queries. [Job 160677580680](https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/51967216709/job/160677580680)
passed on the same revision with 1,920 logged queries. Neither job identified
which connection served the failed request.

