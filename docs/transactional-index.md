# Transactional Index Engine 1.0 (draft)

One AdvancedRAG process owns each family of Qdrant collections (chunks, document cards, graph entity profiles and community reports). Production uses `index-journal.sqlite3` next to `INGEST_JOB_STATE_PATH` unless `INDEX_JOURNAL_PATH` overrides it. Programmatic callers opt in with `transaction_journal_path`. Keep the journal on durable local storage with restricted permissions, sufficient free space and backups. Undo records include document content and vectors. Do not delete an active journal.

Stop the API before starting standalone MCP over the same index, even with a Qdrant server. Use the same absolute journal path on the same host, collection names and derivative settings. The lease only coordinates processes using the same local file. Each named KB gets a child journal beside the default journal. Read-only MCP takes the lease and refuses pending work before restoring the index. It leaves undo records for the original writer. Restart that writer with the original configuration to recover. MCP with `--allow-write` can replay pending writes and exposes mutation tools. The CLI releases both leases and the shared client when it exits.

Each mutation records original Qdrant IDs, vectors and payloads, including absent IDs for new inserts, in SQLite with synchronous=FULL before writing. The exclusive index lock isolates API retrieval from mutations. A successful commit atomically clears undo records; errors reverse all records in reverse sequence, then restore in-memory BM25/cards/graph without model inference. Startup repeats undo before loading index state. A failed undo retains all entries and blocks data endpoints until storage is repaired and the process restarted. Markdown manifest changes participate in the same undo log. Production refuses incomplete document-card/graph generation instead of retaining stale derivatives. Existing nontransactional local mode remains supported.

Limits: single-process only; no distributed atomicity or external Neo4j mirror. Qdrant collection creation/configuration is not journaled. Qdrant must acknowledge durable writes and have exclusive collection ownership; network partition with delayed remote requests, filesystem loss, external writes, storage corruption, and multi-node failover are not proved safe. The journal is not a substitute for backup. Queries started before commit may finish with their earlier snapshot. Benchmark is a small retrieval-only corpus; same-runner sequential A/B (warm model cache and normal runner variance), not a production load test. Journal writes add indexing overhead; quantify before large-scale deployment.

Qdrant cosine normalization can introduce float32 rounding on reopen/upsert. Tests require exact point IDs and payloads, and vector equality within relative 1e-6 / absolute 1e-7; bitwise vector equality is not claimed. Tests also exercise the CI Qdrant server and API fail-closed readiness.

For offline snapshot and state checkpoints, see [Disaster Recovery Engine](disaster-recovery.md). The journal itself is not a backup.

### Replacing files and deleting records

`AdvancedRAG.add_files` checks every file before replacing any of them. A blank
text file, an empty JSON list, a header-only CSV or a PDF with no extractable
text fails the batch. A nonblank page or record that disappears during
splitting also stops the replacement. The previous revision stays searchable.

The loader reads each file once into memory. PDF, DOCX, HTML, Markdown, CSV,
JSON and text parsers consume the same bytes used for the source SHA-256.
An expected digest in metadata must match. A change to file identity, length
or modification time detected during parsing aborts the load. Keep input files
stable while publishing a batch. Reading separate files does not take a
filesystem snapshot of the directory. Allow space for one raw file alongside
its parsed content. Catalog extraction parses the stored bytes directly and
retains its existing DOCX expansion and extracted text limits.

Markdown refresh stops on a missing or unreadable directory, an incomplete
load or a changed file digest. It checks the revisions in the index as well as
the manifest. An accessible folder with files removed still requests removal
of those Markdown files. Use the same root and manifest after a restart.

Deletion matches passages first. A filter matching only a card leaves the
index unchanged. Select a whole file or complete source positions, for example
`{"source": "upload/accounts.csv", "row_number": 2}`. A filter that splits
one indexed file position is refused because another passage may carry the
same text. The API returns HTTP 400 for this case. Deleting a position
invalidates the affected file's card and graph profiles and updates community
reports. The remaining positions retain their original numbers. To regenerate
the file's summaries, index a revised source file. Deleting indexed records
does not edit the original file.

### Recovering queued uploads

Advanced API uploads record the destination, file names and SHA-256 of the
accepted bytes in the private job state when `INGEST_JOB_STATE_PATH` is set.
The loader checks each digest before parsing the same bytes. The manifest is
omitted from job responses. Protect the state file and its adjacent
`ingest-spool` directory together. The checks detect accidental drift.
Someone able to replace both files and state can also change the digests.

On startup, a `rag-ingest-v2-` directory requires a matching manifest and
an exact inventory. Jobs written before this change retain their old replay
behavior and cannot establish the original byte digest. Older jobs without
a destination still belong to the default knowledge base.

An ordinary failed upload needs resubmission. An interrupted upload that
fails during replay keeps its payload. Newer replays for the same knowledge
base wait for repair, so an older revision cannot overwrite them later.
Other knowledge bases can finish replay. Readiness and data requests remain
blocked while any recovery is unresolved. Duplicate job IDs or shared
payload directories prevent startup before cleanup.

The two job status endpoints remain available during recovery. If a job's
saved filename list or upload manifest is inconsistent, the response shows
an empty file list. The stored inventory and staged files remain available
for diagnosis. Do not infer that the upload was empty from this response.

1. Inspect `GET /ingest` if the service is running. Stop the owner and
   preserve a private copy of the state, spool, journal and store.
2. Compare the affected job, original files and destination to a trusted
   copy. Restore the accepted bytes and corresponding state. If those are
   unavailable, restore a consistent backup before reimporting changes.
   Never change a digest to match an unverified file.
3. Restart one owner. Check `/ready`, the replayed jobs and the latest
   revision in each affected knowledge base. Successful replay removes
   its staged files.

Run `python -m pytest -q tests/test_upload_recovery.py tests/test_knowledge_bases.py`
for the isolated restart cases.

### Interrupted bulk upserts

The manager validates ID uniqueness across the entire input. It captures and
commits one window of up to 128 IDs before issuing its two writes of up to 64
points each. A failed write stops the import before later windows are captured.
Rollback still includes the whole current window, even if the second write
never started. Delete-by-ID and filter operations still capture their full
selection before the single delete request. The SQLite record format and
reverse replay order are unchanged. Startup also replays journals written by
the previous version, including all IDs it captured in advance.

If the first 64-point upsert times out and its rollback delete loses its
acknowledgement, a 260-point replacement retains one undo record for the
first 128 IDs. A failure after all 260 points have been written retains
three records if rollback is interrupted. Both cases block reads and writes.
Check which writes started before interpreting the record count. A missing
response alone cannot distinguish an applied write from an unapplied one.

### Restart after an interrupted rollback

Before replay, the journal checks each collection mentioned in a point record once.
Listing collections, dropping an absent collection and replaying undo records open
the Qdrant client without creating a collection or calling the embedding model.
The shared client lease covers the checks and all subsequent undo operations.
If a target is missing or its existence cannot be confirmed, recovery stops before
modifying points or manifests and retains the journal. Restore the complete
affected collection from a consistent backup before restarting the owner. Undo
records only cover IDs involved in the transaction. They cannot restore unrelated
data or identify a different collection that was given the same name.

Stop serving the affected index and preserve the journal, storage and original error. Restore connectivity and verify that outstanding requests have settled before starting one owner on the same journal and collection topology. A timeout alone cannot tell you whether a remote write took effect. Startup replays all batches in reverse order. An interrupted replay retains all batches, including those for which the server may have applied a delete before losing its acknowledgement.

Calling `close_transaction_journal()` ends that pipeline's lease. Discard the pipeline after shutdown. A released journal cannot begin work, replay or clear a replacement owner's transaction. If startup fails, the pipeline closes the Qdrant client it created, preserving the original exception. A caller-supplied store remains the caller's responsibility.

The full-text reader checks index availability under the same read lock as
search and document listing. This includes follow-up pages and missing names.
When recovery is required, MCP tools return an error without document text,
collection names or journal details. Restart the owning pipeline only after
checking storage and the original failure.

Run `python -m pytest -q tests/test_index_recovery_restart.py tests/test_index_transaction.py` with an isolated `QDRANT_TEST_URL` to cover both the embedded and server paths. The tests simulate lost responses after acknowledged writes and an interrupted restart. Delayed writes that arrive after rollback remain outside this guarantee.

### Reusing an embedded Qdrant collection name

The pinned qdrant-client 1.20.0 local backend can leave SQLite files behind when a collection is dropped on Windows. Under the exclusive client lease the manager closes the named collection before deleting it and checks the storage path after deletion and before creation. The implementation relies on the pinned local backend's collection registry and path validation. Run `tests/test_qdrant_access.py` on Windows and Linux before changing that dependency.

An `Unregistered Qdrant collection storage` error means the on-disk directory still exists without a corresponding collection in the registry. Stop the writer, preserve a copy of the entire store and catalog, and investigate the failed removal. Restore a consistent backup or rebuild into a fresh directory from the verified catalog. The manager will neither adopt nor erase unregistered files. A failed drop leaves the outcome uncertain until checked. For a lost creation response, restart explicitly and reconcile the catalog with the registered collection before replaying pending work.
