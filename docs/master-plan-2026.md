# Master Plan — 2026-12-07

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | 4/4 latest; monitor after two failures |
| Core | Benchmark cache / selective executor | Continued acceptance |
| Book | Hierarchical semantic, compression, verification, fidelity, quarantine, real-book suite | Existing CI evidence; real-book semantic acceptance incomplete |
| Book | Multi-level summary, deep reading, critical review, multi-book, argument map, cross-book relations | Integrated tests pass |
| Book | Semantic matching | 15/15 synthetic tests pass |
| Book | Entity attribute binding | 16/16 synthetic tests pass |
| Book | Real-model semantic matching | BGE-M3 authored pilot PASS: 11/12, precision 1.0, recall 0.9167 |
| Book | Reviewed knowledge graph | Integrated: 11/11 graph tests PASS on 597605c |
| Reasoning | Automatic entity extraction, relation inference, cross-book synthesis, deep review generation | Not implemented |
| Reasoning | Multilingual NLI, router, local generation | Failed gates |
| Production | Container security, historical secret review | Failed gates |
| Production | Acceptance | Blocked; PR draft, no merge |

Next: review real-model pilot precision/recall and errors before expanding inference; retain strict security gates, investigate recurrent Qdrant instability and resolve NLI/router/local generation blockers. Real authorized books and genuinely independent review remain required. No blanket exemptions, no history rewrite or production approval.

## Checkpoint 2026-12-07 — graph persistence candidate
597605c: 14/19 pass, 5 fail; standard 1137 passed/1 skipped; long-form 302 passed. Five failed gates remain unchanged. Add private SQLite snapshot storage with atomic compare-and-swap, FULL synchronous rollback journal, source/review rebuild and exact payload parity on read; exact phrase and bounded reviewed-edge traversal, work/edition filtering. Nine synthetic tests cover restart, conflicts, rollback, corruption, stale review, traversal, isolation, limits and permissions. Targeted GitHub-hosted workflow pending. This is snapshot persistence, not incremental SQL graph indexing, fast cache, authenticated storage, backup/restore drill, automatic inference or production acceptance. Private trusted local directory required; no paid inference, no default changes, no merge.
Next: targeted acceptance, integrate only after PASS; then normalized incremental graph index and measured retrieval A/B, series intelligence, independent real-book quality, NLI/router/security remediation. No threshold relaxation.
