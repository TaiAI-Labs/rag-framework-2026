# Master Plan — 2026-12-07

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | 3/4 on 8ef91c5; default retrieval Bad file descriptor; recurrent failure unresolved |
| Core | Benchmark cache / selective executor | Continued acceptance |
| Book | Hierarchical semantic, compression, verification, fidelity, quarantine, real-book suite | Existing CI evidence; real-book semantic acceptance incomplete |
| Book | Multi-level summary, deep reading, critical review, multi-book, argument map, cross-book relations | Integrated tests pass |
| Book | Semantic matching | 15/15 synthetic tests pass |
| Book | Entity attribute binding | 16/16 synthetic tests pass |
| Book | Real-model semantic matching | BGE-M3 pilot passed: precision 1.0, recall 11/12; synthetic sources |
| Book | Reviewed knowledge graph | 11/11 integrated tests pass |
| Book | Graph persistence and retrieval Phase 1 | Integrated 9/9 PASS on 8ef91c5 |
| Reasoning | Automatic entity extraction | Leading conditional regression fixed; integrated CI PASS |
| Reasoning | Relation inference, cross-book synthesis, deep review generation | Not implemented |
| Reasoning | Multilingual NLI, router, local generation | Failed gates |
| Production | Container security, historical secret review | Failed gates |
| Production | Acceptance | Blocked; PR draft, no merge |

Next: evaluate entity proposal coverage and precision; expand real-model matching to a held-out corpus before expanding inference; retain strict security gates, investigate recurrent Qdrant instability and resolve NLI/router/local generation blockers. Real authorized books and genuinely independent review remain required. No blanket exemptions, no history rewrite or production approval.

## 0320ab6 acceptance and recovery
19/19 completed, 12 passed, 7 failed. Python 3.12: 1150 passed, 1 failed, 1 skipped; long-form: 315 passed, 1 failed. One shared regression: a sentence beginning with Nếu was mistakenly parsed as an entity. Fix rejects leading Nếu/Khi (including whitespace and case variants), preserving existing assertions. Two additional regression cases. Quality gate and Qdrant passed. NLI, router, local generation, security and container still fail. Prioritize restoring standard CI and long-form before further reasoning changes; no gate relaxation, no merge.

## Graph persistence integration checkpoint
Candidate 017a255, run 47755917147: lint and 90 combined tests passed, including nine storage tests. Seven dependency blobs identical on 0320ab6; intervening 57ec368 only changes entity extraction, its tests and plan. Preserve its leading conditional correction and new tests. Integrate only graph store source and tests into existing long-form workflow, no experimental push workflow. Snapshot reads rebuild and revalidate source/reviews; no incremental SQL index, acceleration, encryption or backup drill. Next P0: restore standard and long-form CI; then normalized incremental graph index with retrieval A/B, exact parity, rollback and restart tests. Independent real-book quality and five preexisting failed gates remain blockers. Keep Draft, no merge.

## 8ef91c5 acceptance and Phase 2A candidate
13/19 passed, 6 failed; Python 3.12 1162 passed/1 skipped, long-form 327 passed including nine persistence tests. Qdrant transport 3/4, default retrieval httpcore/httpx ReadError Bad file descriptor; no-keepalive retrieval and both sustained modes passed. Do not change transport defaults based on one run. P0 recurrent transport diagnosis remains open alongside five previous failed gates. Phase 2A adds opt-in point-in-time in-memory normalized SQL graph projection with indexed adjacency and exact phrase hits; one full source/review validation at session construction, repeated bounded queries, exact parity tests, separate setup and query timings. Seven new test cases and 240-query synthetic A/B, pending targeted CI. Session is not live and must reopen after source/review change; no incremental persistent SQL writes or acceleration claim yet. Phase 2B persistent incremental index, transactional parity, crash recovery and larger workloads remain pending. Independent real-book labels, NLI/router/local generation/security remain blockers. No default promotion, paid API or merge.
