# Master Plan — 2026-12-07

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | PASS on a033e46; intermittent transport unresolved |
| Core | Benchmark cache / selective executor | Continued acceptance |
| Book | Hierarchical semantic, compression, verification, fidelity, quarantine, real-book suite | Existing CI evidence; real-book semantic acceptance incomplete |
| Book | Multi-level summary, deep reading, critical review, multi-book, argument map, cross-book relations | Integrated tests pass |
| Book | Semantic matching | 15/15 synthetic tests pass |
| Book | Entity attribute binding | 16/16 synthetic tests pass |
| Book | Real-model semantic matching | BGE-M3 pilot passed: precision 1.0, recall 11/12; synthetic sources |
| Book | Reviewed knowledge graph | 11/11 integrated tests pass |
| Book | Graph persistence and retrieval Phase 1 | 9/9 storage tests integrated; full source revalidation |
| Book | Graph index Phase 2A | 7/7 integrated tests pass; earlier 240/240 parity |
| Book | Persistent graph projection Phase 2B | 6/6 integrated tests pass |
| Book | Disk graph query Phase 2C | Integrated 4/4 PASS on a033e46 |
| Book | Graph crash recovery | Targeted 37/37 PASS including four recovery tests; carried into scale candidate |
| Book | Graph scale acceptance | Source-backed 64/256 node cases, 240/1000 queries pending |
| Core | Sustained mixed read/write | 4/4 recovered; intermittent timeout unresolved |
| Reasoning | Automatic entity extraction | Leading conditional correction accepted; integrated suite green |
| Reasoning | Relation inference, cross-book synthesis, deep review generation | Not implemented |
| Reasoning | Multilingual NLI | Baseline 27/36; clause 31/36; relevance 31/36, one false entailment; no promotion |
| Reasoning | Router, local generation | Failed gates |
| Production | Container security, historical secret review | Failed gates |
| Production | Acceptance | Blocked; PR draft, no merge |

Next: evaluate entity proposal coverage and precision; expand real-model matching to a held-out corpus before expanding inference; retain strict security gates, investigate recurrent Qdrant instability and resolve NLI/router/local generation blockers. Real authorized books and genuinely independent review remain required. No blanket exemptions, no history rewrite or production approval.

## 0320ab6 acceptance and recovery
19/19 completed, 12 passed, 7 failed. Python 3.12: 1150 passed, 1 failed, 1 skipped; long-form: 315 passed, 1 failed. One shared regression: a sentence beginning with Nếu was mistakenly parsed as an entity. Fix rejects leading Nếu/Khi (including whitespace and case variants), preserving existing assertions. Two additional regression cases. Quality gate and Qdrant passed. NLI, router, local generation, security and container still fail. Prioritize restoring standard CI and long-form before further reasoning changes; no gate relaxation, no merge.

## Graph persistence integration checkpoint
Candidate 017a255, run 47755917147: lint and 90 combined tests passed, including nine storage tests. Seven dependency blobs identical on 0320ab6; intervening 57ec368 only changes entity extraction, its tests and plan. Preserve its leading conditional correction and new tests. Integrate only graph store source and tests into existing long-form workflow, no experimental push workflow. Snapshot reads rebuild and revalidate source/reviews; no incremental SQL index, acceleration, encryption or backup drill. Next P0: restore standard and long-form CI; then normalized incremental graph index with retrieval A/B, exact parity, rollback and restart tests. Independent real-book quality and five preexisting failed gates remain blockers. Keep Draft, no merge.

## 8ef91c5 acceptance and NLI diagnostic
19 completed, 13 passed, 6 failed. Python 3.12 1162 passed, 1 skipped, 16 subtests; long-form 327 passed. Graph snapshot and entity correction integrated. Qdrant default retrieval failed with Bad file descriptor; three other jobs passed. NLI full premise 27/36 (9 entailment, 11 neutral, 7 contradiction), 2 false entailments; clause candidate 31/36, 1 false entailment; conservative consensus 8 true acceptances, zero false, insufficient coverage. Add bounded reverse-pair diagnostic on same locked model, 36 extra pairs, 120s cooperative deadline, 18432 tokens; only decisive reverse contradiction vetoes forward acceptance. Four synthetic tests. Original gate and fixture unchanged. No model promotion or automatic reasoning; reverse veto cannot improve classification. Next P0: resolve NLI classification and Qdrant recurrence, security/container, router and local generation; graph indexing A/B remains planned. Keep draft, no merge.

## b3cbf14 acceptance and indexed session integration
13/19 passed, 6 failed; Python 3.12 1166 passed/1 skipped, long-form 327 passed. Qdrant transport passed but sustained 100k/20 job failed with ReadTimeout; no retry/timeout change or default promotion. NLI gate remains failed; preserve parallel reverse diagnostic. Candidate 5a408fe run 47770161697: lint, 43 tests and 240-query exact parity passed. Baseline 509.124 ms, indexed 7.319 ms, setup 2.546 ms, synthetic small graph only. Integrate three tested files, existing long-form tests only, no extra workflow. Session is point-in-time and must reopen after review changes. Next Phase 2B: persistent normalized index, atomic incremental diff, exact source/review revalidation, restart and rollback parity, larger benchmark. No production acceptance. Independent real-book reviews and existing security/NLI/router/generation blockers remain P0. Keep draft, no merge.

## b3cbf14 acceptance and relevance diagnostic
19 completed, 13 passed, 6 failed. Python 3.12 1166 passed, 1 skipped, 16 subtests; long-form 327 passed. NLI unit tests 14/14; reverse diagnostic 7 accepted true, 1 false, 3 vetoes (2 true and 1 false removed); reject as acceptance policy. Baseline 27/36, clause 31/36 unchanged. New deterministic lexical-overlap clause selection reuses observed logits, zero extra inference, retains full premise on ties or zero overlap. Five synthetic tests. Evaluation cases are exposed development data, not held-out evidence; no threshold tuning or baseline gate change. Qdrant transport 4/4; sustained mixed 3/4, 100k/20 ReadTimeout; no timeout or load change. P0: independently evaluate alternative NLI model on disjoint data, investigate transport recurrence, security/container, router/local generation. P1: normalized graph index and retrieval A/B. No production approval or merge.

## b073b9e acceptance and persistent graph projection Phase 2B
19 completed, 14 passed, 5 failed. Python 3.12 1178 passed, 1 skipped, 16 subtests; long-form 334 passed; NLI 19 unit tests passed. Relevance candidate 31/36, 9 true accepted and 1 false; no improvement over strongest clause. Reject promotion, next independent alternative model evaluation. Sustained 4/4 recovered and Qdrant passed; no causal resolution. Phase 2A 7 integrated tests passed. Add opt-in persistent normalized node/edge/hit projection, atomic incremental row diffs and snapshot CAS, exact source and projection revalidation on open; six tests pending. Existing in-memory session still rebuilt, no disk query speedup or large scale benchmark claimed. Private directory required; no encryption or production approval. Next: verify rollback with changed rows, larger retrieval A/B, alternate NLI model on disjoint data, router/local generation and security/container blockers. Keep draft, no merge.

## f965c96 acceptance and disk query Phase 2C
19 completed, 14 passed, 5 failed. Python 3.12 1184 passed, 1 skipped, 16 subtests; long-form 340 passed, including six persistent projection tests. Qdrant and sustained both 4/4. Add opt-in DiskGraphSession: rebuild authorized source graph and validate exact snapshot and normalized projection within the same read transaction used for queries; slot-scoped SQL, deterministic ordering, no RAM SQL rebuild. Four synthetic tests include parity across filters/depth/limits, restart and slot isolation, rollback of changed rows, stale review and tampering. DELETE journal read transaction may block writers; close promptly. Full validation still uses memory; edge output scans slot edges; no speed or scalability claim. Next: integrated CI, direct disk/RAM A/B including setup, writer contention and larger graph; alternative NLI model on disjoint data remains P0 along with router/local generation/security/container. No merge or gate relaxation.

## a033e46 acceptance and graph scale candidate
14/19 passed, five existing failed gates; Python 3.12 1188 passed/1 skipped; long-form 344 passed, including four direct disk query tests. Crash branch 01f4124 run 47784065439: 37 tests passed including four recovery cases. Carry exact recovery test into scale experiment based on a033e46, retaining integrated ordinal schema and DiskGraphSession. Source-backed synthetic workloads 4x8 and 8x16 chapters, 64/256 nodes and 32/128 reviewed edges, 240/1000 queries, exact digest parity RAM/disk, build/setup/query/update timings, Python traced allocations (not process RSS), revision update and restart checks. No risk-policy or source-budget relaxation; target sizes may fail if existing gates exclude claims. 500/1000 nodes and independent real books remain pending. No speed promotion; timing includes tracing and digest overhead. P0 five failed gates, independent quality and recurrent transport remain unresolved. Next integrate recovery and scale tests after targeted PASS, then larger validated workloads and schema versioning. No merge.
