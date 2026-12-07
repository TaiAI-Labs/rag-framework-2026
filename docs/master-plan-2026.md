# Master Plan — 2026-12-07

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | PASS on f965c96; intermittent transport unresolved |
| Core | Benchmark cache / selective executor | Continued acceptance |
| Book | Hierarchical semantic, compression, verification, fidelity, quarantine, real-book suite | Existing CI evidence; real-book semantic acceptance incomplete |
| Book | Multi-level summary, deep reading, critical review, multi-book, argument map, cross-book relations | Integrated tests pass |
| Book | Semantic matching | 15/15 synthetic tests pass |
| Book | Entity attribute binding | 16/16 synthetic tests pass |
| Book | Real-model semantic matching | BGE-M3 pilot passed: precision 1.0, recall 11/12; synthetic sources |
| Book | Reviewed knowledge graph | 11/11 integrated tests pass |
| Book | Graph persistence and retrieval Phase 1 | 9/9 storage tests integrated; full source revalidation |
| Book | Graph index Phase 2A | 7/7 integrated tests pass; earlier 240/240 parity |
| Core | Sustained mixed read/write | 4/4 recovered; intermittent timeout unresolved |
| Book | Graph persistent index Phase 2B | Integrated implementation 6/6 PASS; distinct disk-query experiment 35/35 PASS, not integrated |
| Book | Graph crash recovery | Four targeted regression cases added; CI pending |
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

## f965c96 acceptance and crash recovery candidate
19/19 complete, 14 pass, 5 fail; Python 3.12 1184 passed/1 skipped, long-form 340 passed including six persistent projection tests. Both transport and sustained mixed passed, intermittent root cause unresolved. Separate experiment 00038eb run 47779832468: 35 tests, 240/240 parity; memory setup/query 3.614/7.464 ms, disk session 2.640/8.307 ms, no-op projection mutations zero. Distinct implementation from integrated f965c96: ordinal edge keys and open_session rebuilds in-memory index, versus stable edge ID and direct disk views on experiment. Do not import incompatible schema or claim disk-query performance for PR. Preserve integrated implementation. Add four tests on integrated API: subprocess os._exit before snapshot update after projection changes, after committed update, changed-row rollback, and trigger-enforced zero no-op projection writes. Verify exact old/new revision, other-slot isolation, SQLite integrity check, stale-source rejection and query parity. No power-loss or kill-during-fsync claim. Targeted GitHub-hosted CI pending. Next P0: verify crash drill and integrate tests; alternative NLI disjoint evaluation, router, local generation, container/history security, independent book quality. P1: larger graph benchmark and versioned schema migration before any direct disk index adoption. No default change, no merge.
