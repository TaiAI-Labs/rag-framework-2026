# Qdrant transport stability and NLI pilot containment — 2026-12-03

## Local client lifecycle experiment

One Qdrant manager and its nested siblings share a client and a search limit.
First use is serialized. An owner close or collection drop waits for admitted
operations, including queued searches and journal reads or rollback writes.
New calls wait while draining. Closing a sibling detaches only that manager.
Dropping a collection detaches its aliases. A memory-backed owner retains the
shared client on drop so the other collections survive. Closing the owner
releases the client and therefore ends an in-memory database.

A drop retires retrievers for that name before sending the delete. A lost
acknowledgement can mean the server already removed the collection. Reusing
the name must never make an old retriever read or write its replacement.
The manager and both load probes require a positive deletion result. A
negative result raises an error and an exception propagates unchanged.
Check collection state before deciding how to recover. The manager never
retries the delete. A failed existence check sends no delete and leaves
live handles attached. For persistent embedded storage, a failure after
closing the registered collection discards the shared client so it can
reopen the on-disk data safely.

Collection creation also requires an explicit positive result before a store
becomes available. Managed dense writes check each 64-point batch, including
precomputed vectors. The number of embeddings must equal the input count.
Point upserts, deletes and journal replay require `completed` with `wait=True`.
An HTTP 200 with `acknowledged` or `wait_timeout` leaves completion uncertain.
The current transaction stops and enters rollback. If the undo request also
lacks confirmation, the journal retains every record and the pipeline blocks
reads and writes until recovery succeeds. Raw client calls outside the
manager and stores without a journal have no transactional rollback guarantee.

Run `python -m pytest -q tests/test_index_recovery_restart.py tests/test_qdrant_access.py`
to exercise missing acknowledgements, including a second-batch interruption,
blocked requests and explicit restart. Server cases inject the incomplete
status after an actual operation on an isolated collection.

Set `RAG_QDRANT_MAX_INFLIGHT` before constructing the owner. The default
`0` sets no concurrency limit. A positive integer caps simultaneous manager
searches across the family, including query embedding and LangChain retriever
invocation. It does not limit writes or replace a request deadline. Waiting
for a slot consumes wall time. Each independent owner has a separate limit.
Errors propagate to the caller on the first attempt. No HTTP timeout, pool
or retry settings are changed.

Acquire a new LangChain retriever after close or drop. Old retrievers fail
without reopening a collection. A cancelled async call can leave a worker
running until its synchronous request finishes. Close waits for that worker.
Raw handles from `.store` or `.store.client` are outside the lifetime guarantee.
Use `with manager.borrow_qdrant_client() as client` for synchronous direct
operations and keep the handle inside that block. Do not close or drop from
inside an active call. Use the application transaction lock for multi-step
logical updates and coordinate application shutdown with ingestion.

Run `python -m pytest -q tests/test_qdrant_access.py tests/test_index_transaction.py tests/test_combined_retrieval_transaction.py`.
Server cases use a disposable `QDRANT_TEST_URL`. The fault injection cases
exercise lifecycle invariants. They cannot establish the cause of the
intermittent REST ReadError (#21) or ReadTimeout (#15).

## Isolated loopback transport comparison

The dedicated 10k retrieval and 100k transaction diagnostics use three arms
on pull requests. A manual run can also set `include_connection_close`.
The service is fixed at `http://127.0.0.1:6333`. Only the benchmark process
can opt in. Production does not read the benchmark transport variable.

| Arm | Maximum connections | Maximum idle connections |
| --- | ---: | ---: |
| `default` | Client default | Client default |
| `no_keepalive` | 100 | 0 |
| `retain` | Unlimited | 100 |
| `connection_close` (manual) | Client default | Client default |

For qdrant-client 1.20.0, the default on 127.0.0.1 is unlimited connections
and zero idle connections. The historical second arm therefore changes
capacity on this host. The third arm holds capacity fixed and changes idle
reuse. Do not assume these defaults for another host or library version.
Each report stores the requested override, versions and mode. The application
client, request deadlines, transaction workload and acceptance rules stay fixed.

The manual arm sends `Connection: close` with the HTTP/1.1 request. This lets
the protocol finish the connection at the response boundary. The zero-idle
pool control can still assign a connection during the interval between
response completion and pool cleanup. Check both query and write TCP starts
against request counts. An explicit close may increase socket use and
latency. Compare the unmodified default on the same host and record all
failed runs. This setting is available only inside the diagnostic process.

Request and cleanup diagnostics retain up to eight nested exception types,
including numeric OS error codes if present. They omit exception messages and
request bodies. A failed benchmark remains failed after successful cleanup.
Use the phase and cycle to distinguish ingestion, concurrent requests,
rollback and cleanup. Inspect `index_recovery_required` before interpreting
collection status after a failed mixed workload. A green collection can still
contain uncommitted points.

A controlled two-thread experiment on a disposable Qdrant 1.20.3 service
reproduced a connection closing while a second request was active under both
zero-idle configurations with httpx 0.29.0 and httpcore 1.0.9. Keeping idle
connections avoided that particular interleaving's read error. This experiment
imposed a specific order of events. It cannot determine the cause of past
runner failures or establish a rate of spontaneous timeouts. Keep #15 and
#21 separate and retain all incomplete measurements.

## Matching queries to server logs

The dedicated probe scripts set `RAG_BENCHMARK_QUERY_TRACE` to `retrieval`
or `mixed` for the benchmark process. Tracing requires the isolated CI
environment, a credential-free loopback service and a synthetic collection.
The scripts require a fresh report directory. They leave the benchmark exit
status intact and record the collector exit status separately.

Each client numbers POST requests to its own collection's query endpoint.
The Actix access log includes the synthetic User-Agent `rag-probe/<id>`.
The collector joins by collection and ID, independent of log order. It
keeps aggregate counts and up to 32 exceptional pairs per mode. The client
report stores at most 512 requests and three ordered failures per request.
It excludes payloads, original headers and exception messages. Latency,
offset to receiving headers and time spent waiting for headers are measured
in microseconds on a monotonic clock. The request start timestamp is UTC.
An absent header timing means the event was not observed.

If ingestion fails before the first query, a valid client trace still yields
an incomplete summary, even with no query access logs. The v4 collector
also joins PUT requests for the exact points endpoint using a separate
`rag-upsert/<id>` User-Agent. It counts connections, HTTP statuses and slow
writes (at least five seconds), and pairs up to eight client failures with
their server responses. Each collection has a limit of 2,048 write IDs.
Requests beyond that limit still run and invalidate the observation.
The collector accepts archived v3 traces with their original query-only
matching rules and archived v4 traces with query and upsert matching.
A single report cannot combine trace versions.

The dedicated 10k retrieval probe writes v6 traces. It retains v4 upsert
matching and records the HTTP/1.1 connection ID, accepted request number,
worker count, route and pool close timing of each query. Check the
[connection diagnostic](qdrant-retrieval-transport-diagnostic.md) for
interpretation, coverage limits and the local 20-worker reproduction.

The [mixed diagnostic](qdrant-optimization-transport-diagnostic.md) writes
v8 traces with cycle, task, connection and header timing for each query.
It samples peer shutdown flags on reused connections and on header errors.
A consecutive tagged point call can supply the previous response time.
Archived v7 traces retain their original query-only predecessor rules.
It preserves the v5 matching of POSTs to the exact
points and points/delete endpoints, using separate `rag-retrieve/<id>`
and `rag-delete/<id>` sequences. This covers reading old points by ID and
deleting points during normal operation or rollback. Scroll, count and
collection administration are outside this comparison. The same request
number can occur on all four endpoints. Match by collection, endpoint and
ID together. A failed write and a failed rollback each retain their own
observation, even before the first search. Limits of 2,048 IDs and eight
failure examples apply independently to each point operation.

The 100,000-point fixture uses 782 initial ID lookups. Each of five cycles
adds three lookups for new versions and two for displaced versions. The two
replacements and final removal issue three deletes per cycle. Verification
requires 807 ID lookups and 15 point deletes per mode in addition to the
query and upsert checks. Extra rollback calls remain visible in an incomplete
run. These counts describe the fixed workload only.

The current 64-point client batches produce 157 PUTs per retrieval mode
and 1,563 initial PUTs plus 15 updates per mixed mode. V4 requires these
counts, a matching ID and HTTP 200 for every write, and no client or
transport-stage errors. Review the expected counts if the workload changes.
Inspect the journal and actual contents after a failed write. A missing
acknowledgement leaves the write outcome uncertain and a successful HTTP
response can precede a transaction rollback.

For a complete match, each retrieval mode must have 480 queries (160 warmups
and 320 measured) and each mixed mode 420 (400 reads and 20 writer checks).
A missing mode, unmatched request, error, conflicting status or overflow
keeps `client_correlation_verified` false. A successful collector exit only
means it could produce a summary. A server HTTP 200 cannot prove receipt by
the client. A missing log line cannot prove the server received nothing.
Keep the benchmark result and production approval separate from this check.

Run `python -m pytest -q tests/test_qdrant_query_trace.py tests/test_qdrant_connection_trace.py tests/test_qdrant_mixed_connection_trace.py tests/test_qdrant_peer_trace.py tests/test_qdrant_server_query_summary.py`
for the offline checks. The probes pipe isolated access logs directly to
`python -m scripts.qdrant_server_query_summary --family retrieval --correlate`
or the corresponding `--family mixed` invocation. Omit `--correlate` for
the original aggregate-only format.

## Historical measurements

1b96f6f3: 14 workflows complete (7 pass, 6 fail, 1 skip). CI, quality, recovery, library, real concurrency, mixed and transaction A/B pass. Retrieval load 47032629191 fails 10k only (job 144001097524, HTTPX ReadError errno 9 Bad file descriptor); 50k and 100k pass. Sustained 47032629265 fails 100k/80, legacy, five cycles/eight workers (job 144001078751, two ReadTimeouts ~5.62 s, collection green, 100000 points, 80192 indexed). Three other sustained jobs pass. No confirmed causal link between transport errors, pool reuse, indexing or runner load. Both failed jobs installed qdrant-client 1.20.0, httpx 0.29.0, httpcore 1.0.9, langchain-qdrant 1.1.0. No dependency downgrade, timeout increase, retry, workload reduction or production changes.

Add isolated A/B at exactly the failed workload sizes with default REST and no keepalive (100 max connections, zero idle reuse), two workloads/four jobs. Qdrant client documents passing additional kwargs to REST client. Existing workflows use default unchanged. Patch scoped only to benchmark process and loopback service, no credentials, preserve sibling ownership; failure propagates, no fallback. Report installed transport versions, partial successful modes and failed worker return code. Mixed failure profiling retained. No candidate promotion based on one run; distinguish environment, connection reuse, index status and actual latency; if no benefit, reject no-keepalive. Existing server image and client pins, workloads, thresholds and CI gates remain unchanged.

NLI pilot 47032629226 completed, 27/36 correct (entailment 9, neutral 11, contradiction 7), 9 accepted true, 2 accepted false, P95 230.4 ms, peak RSS 2535886848. Reject model for live integration, do not tune thresholds against exposed cases. Record seven SHA256 file/size entries from verified pinned-revision CI inventory in dedicated NLI-only lock (not part of existing two-model acceptance manifest). Upstream metadata previously checked and three initial public hash pins verified; new lock derived from one CI run, not independently signed or independently reviewed. Explicit revision literals in all three HF calls to resolve B615. Public tokenizer hash was flagged as generic-api-key in flat PINS; store standard file digest manifest, no scanner exclusion. History finding remains (7 total, including public digest); independently review historical six and credential revocation. No history rewrite. Trixie 53 HIGH/13 CVE IDs, Bookworm 88/28 IDs, pip audit zero. NLI quality remains blocking for pilot, not approved. Router 133 tests pass; typed calibration mismatch resolved, V3 51/64, 5/16 balanced, 20/20 negatives and zero wrong, unchanged floors fail. Do not integrate NLI or extend router until transport stability and a better separately evaluated model/independent data. No merge or release.

## 2026-12-05 — 9930d3a post-recovery evidence and failure attribution
19 completed workflows, 13 passed and 6 failed. CI, catalog, semantic hierarchy and transaction A/B pass. Qdrant run 47500601990: retrieval both modes passed, sustained no_keepalive passed and sustained default failed legacy workload (ReadTimeout, green collection, 100000 points). No_keepalive legacy/guarded each completed 400 reads, 15 upserts and 5 deletes; p95 reads 11578.77/3688.33 ms, wall 262.64/89.32 s. Prior run had no_keepalive ReadError; this is not sufficient evidence to switch the production transport. No request timeout, workload, threshold, or default changes. Improve mixed workload failure attribution: observe all already submitted futures, preserve first exception in existing read submission order then writer, report bounded role/index/exception/cause including writer when readers fail. This avoids losing secondary writer failures; does not repair network timeout. Four synthetic tests, CI pending. Repeat matched A/B and retain failed attempts before considering changes. Security static analysis passes; historical secrets and container findings remain blockers. Local generation quarantine passes original four cases but fails one benign heading challenge; no promotion. NLI 27/36 with 2 false entailments, conservative variant still 1; router generation aggregates fail, no release. No merge.

## 2026-12-08 — retrieval cleanup failure attribution
554704c: retrieval run 48011644212, 10k job 147290736937 fails combined_guarded; 50k and 100k pass; sustained and transport A/B pass. Traceback identifies delete_collection ReadTimeout, with empty query failure diagnostics; old finally could mask a primary exception and drops any completed measurement if cleanup fails. Server logs include deletion and a slow PUT; ordering alone does not establish cause. Introduce lifecycle phase diagnostics, preserve primary exception, attempt delete and close once, retain completed measurement in failure artifact only (not reports accepted by gate). Cleanup failure still fails the worker. Five tests and existing targeted gate tests wired into retrieval workflow. No retries, timeout change, workload change, production transport modification or gate relaxation. CI pending; root cause unresolved.

## 2026-12-08 — recurrent query failure after integrated Ubuntu change
30f313a retrieval run 48098076233 job 147589561875: 10k combined_guarded failed at query_level_20, balanced route, ResponseHandlingException caused by ReadError / Bad file descriptor, elapsed 65.82 ms. No completed measurement for this mode. This is not the earlier cleanup timeout; phase attribution distinguishes it. Other 50k/100k jobs, sustained and Qdrant transport A/B pass. No causal inference from concurrent Ubuntu integration: benchmark transport reported default with qdrant-client 1.20.0, httpx 0.29.0, httpcore 1.0.9, langchain-qdrant 1.1.0. P0 investigate with matched repeated workloads and preserve failed attempts; no retry, timeout, threshold, corpus or transport default changes.


## 2026-12-09 — repeated 10k acceptance
Run 48103901577 completed all six full arms; default 3/3 PASS, no_keepalive 3/3 PASS, all reports complete, artifact 16188046016. ec991ab retrieval 48104058112 all three sizes PASS, Qdrant A/B and sustained PASS. Retain prior failure record (30f313a, query_level_20, errno 9), no causal finding, no evidence to switch transport defaults, no retries or changed gates. Continue monitoring existing acceptance; no new routine transport workflow.
