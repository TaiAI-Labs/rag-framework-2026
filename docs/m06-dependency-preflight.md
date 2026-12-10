# M06 Knowledge Graph & Entity — dependency preflight

Archive: archive/pre-consolidation-2026-12-09 (ea95934ce3444019d3268f8ae04604bed4ad7013). M05 integration candidate 035e13d is still blocked. This is documentation only; no code restoration or merge.

## Verified direct dependency layers

| Layer | Archived path | Direct book-module dependencies |
|---|---|---|
| Review input | src/books/cross_book_review.py | claim_review_protocol, multilevel_summary, synthesis |
| Graph assembly | src/books/book_knowledge_graph.py | argument_map, claim_review_protocol, critical_review, cross_book_review, synthesis |
| Graph persistence | src/books/book_graph_store.py | book_knowledge_graph |
| Indexed query | src/books/book_graph_index.py | book_graph_store |
| Persistent index | src/books/book_graph_persistent_index.py | book_graph_index, book_graph_store, book_knowledge_graph |
| Disk query | src/books/book_graph_disk_query.py | book_graph_persistent_index, book_graph_store, book_knowledge_graph |
| Entity binding | src/books/entity_attribute_binding.py | claim_review_protocol, cross_book_review |
| Entity resolution | src/books/entity_resolution.py | claim_review_protocol, cross_book_review, entity_attribute_binding |
| Entity proposals | src/books/automatic_entity_extraction.py | claim_review_protocol, cross_book_review, entity_attribute_binding |
| Deferred relationships | src/books/cross_book_relations.py | claim_review_protocol, cross_book_review |
| Deferred semantic matching | src/books/cross_book_semantic_matching.py | claim_review_protocol, cross_book_relations, cross_book_review |

Graph CLI scripts/book_knowledge_graph.py and review CLI scripts/book_cross_book_review.py verified present. No standalone book_graph_crash_recovery.py: crash coverage resides in tests/test_book_graph_crash_recovery.py using PersistentGraphStore. Entity tests share tests/test_book_cross_book_relations.py fixture; inspect and isolate fixture dependency or include only its needed review protocol without promoting advanced relation/semantic behavior. Guessed entity CLI filenames were not found; do not claim their existence. Remaining transitive and dynamic dependency audit required before code restore.

## Sequential acceptance design

1. After M05 squash and post-merge verification, branch from exact accepted master; review archived cross_book_review dependency and preserve source/review identities and exclusion semantics. Do not activate M10 cross-book reasoning. Restore corresponding tests and CLI only with full closure.
2. Restore graph assembly and entity proposals/bindings/resolution, enforce review-required semantics, namespaced work/edition IDs, excluded-work isolation, no automatic relation certainty. Test graph and entity fixtures, preflight reviews before assembly.
3. Restore GraphStore, IndexedGraphSession, PersistentGraphStore, DiskGraphSession. Require exact in-memory/disk parity, restart, compare-and-swap conflicts, transaction rollback, stale review rejection, corruption rejection, private DB path, literal query bounds and slot isolation.
4. Restore archived tests/test_book_graph_crash_recovery.py: abrupt exit snapshot/projection parity, changed-row rollback and no-op row writes. No assertion of power-loss safety beyond actual test.
5. Preserve original book workflow graph commands: python -m scripts.benchmark_book_graph_disk --out book-graph-disk.json; python -m scripts.benchmark_book_graph_scale > book-graph-scale.jsonl. Disk benchmark original pass condition: zero mismatches, blocked invalid operation, unchanged snapshot, restored snapshot, updated snapshot. Scale benchmark checks node/edge counts, changed revision, memory/disk query equality and isolation. Preserve all thresholds and fixtures; synthetic scale is not real-book quality.
6. Fresh exact-head CI, security, applicable graph/rollback and existing regression checks; no merge with blockers. Keep M07 NLI, M08 Router, M09 generation, M10 advanced reasoning and release gates separate. No new runtime defaults.

This plan records inspected imports and tests, not implemented M06 or verified runtime results.

## Fixture isolation checkpoint

Three entity test files import `fixture` from `tests/test_book_cross_book_relations.py`, whose top-level imports pull in the deferred relation CLI and runtime. Their consumers discard the relation pair list and relation labels. Build a shared test-only fixture from identical authored entries, frozen claim reviews and topics, using `prepare_cross_book_review` directly for the topic bundle digest. Return only entries, topics, claim reviews and topic reviews; adapt those three import/unpack call sites, keep assertions unchanged. Validate equality of the topic bundle digest and source-bound claims against the archived fixture before restoring. Keep relation tests and semantic matching in M10; do not copy their runtime dependency just for a test. Exact candidate blob inventory and original graph benchmark commands are in `docs/m06-staging-inventory.json`. No code staged; remaining dynamic audit and all tests require the accepted M05 base.

## Revalidation on preferred M05b candidate — 2026-12-10 22:04 ICT

All 23 planned paths and 4 deferred paths were individually fetched at archive ea95934ce3444019d3268f8ae04604bed4ad7013; their blob SHAs match the original inventory (27/27). All 12 identified local prerequisite files on preferred M05b candidate c8d87ffeb92a9b930e92c106d16ca383afe6a295 were fetched and compared to archive; exact equality (12/12), including the conditional evidence_review and semantic_verification imports, review_protocol and windowed_summary. Their exact identities are now recorded in the manifest. This is static import/dependency evidence, not a successful import/test execution or proof of total dynamic dependency closure.

The archived cross-book review API returns its own topic bundle digest; relation fixture wraps that digest in topic_bundle. Three entity tests import the deferred relation test fixture. When M05b is accepted, reconstruct the test-only first portion (same authored sources, work IDs, reports, claims, topics and reviewer declarations); compare the new direct topic bundle with the archived relation wrapper's topic_bundle in an isolated parity check, then remove the deferred import from M06b tests and preserve original assertions. Do not stage the deferred M10 runtime. Existing structural graph storage/query remains a distinct accepted layer; no replacement, migration or reviewed graph claims until source-bound graph acceptance. Revalidate exact accepted master after M05b merge. No runtime restored, no new test executed, no CI dispatched here.
