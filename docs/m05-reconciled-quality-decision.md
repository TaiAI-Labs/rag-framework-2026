# M05b reconciled quality decision — 2026-12-11

Status: technical PASS, semantic production HOLD.
Master 943b004; preferred draft PR 18 at 9507553; stacked synthetic-only PR 24 at 520eea6. Both exact heads are tested, not merged or accepted for production.

## Verified evidence

- PR 18: fourteen of fourteen workflows, twenty-nine of twenty-nine jobs; Standard CI 953 passed, one skipped, three warnings. Review protocol 63 passed. PR 24: four of four workflows, ten of ten jobs; Standard CI 985 passed, one skipped, three warnings. History and current-tree Gitleaks zero findings on each. All 32 prototype tests remain included.
- Eleven exact-head PR 18 archives were downloaded, independently hashed and matched to Actions artifact metadata. Semantic 16524268444; retrieval 16524724191 / 16525052228 / 16524114574; transaction 16524493353 / 16524158746 / 16524962356; sustained 16525170606 / 16524028926 / 16525586251 / 16525421858. All retrieval, transaction and sustained reports passed with empty failure arrays. Three retrieval sizes each contain 1280 measured queries, no invalid results, both guarded modes recall 1.0. Original unguarded comparison passes 10k, fails 50k/100k. Standard 20-worker guarded legacy to combined p95: 310.887 -> 132.695 ms, 1476.622 -> 225.232 ms, 3389.106 -> 826.114 ms. These are synthetic workload results, not real-model generalization or a causal transport finding. Keep issues 15 and 21 open.
- Hierarchy: lexical 24/24, semantic 24/24, overview 12/12, complete true. Compression: shared 48 scored pairs, 1192 tokens, about 3339 ms. The authored compression comparison is false, partition diagnostic true, independent holdout false. No change to the original quality contract.

## Exact authored failure localization (not independent evidence)

Each row has three important sentences and a selection cap of three. Counts are from the verified semantic artifact, not inferred from workflow status.

| Case | Important IDs | Lexical hits | Global IDs / hits | RRF IDs / hits | Partition IDs / hits |
|---|---|---:|---|---|---|
| water-1 | 2,4,6 | 2 | 2,4,6 / 3 | 1,2,6 / 2 | 2,4,6 / 3 |
| water-2 | 1,3,5 | 2 | 1,3,5 / 3 | 1,3,6 / 2 | 1,3,5 / 3 |
| library-1 | 1,3,5 | 2 | 1,5,6 / 2 | 1,5,6 / 2 | 1,3,5 / 3 |
| library-2 | 2,4,6 | 3 | 1,4,6 / 2 | 1,4,6 / 2 | 1,4,6 / 2 |
| Known total | 12 | 9 | 10 | 8 | 11 |

Later-authored total: lexical, global, RRF and partition all 12/12. Combined known/later-authored: lexical 21/24, global 22/24, RRF 20/24, partition 23/24. RRF meets the two-hit per-case floor, but known aggregate 8 is below lexical 9; original gate fails. Partition exceeds global by one hit on library-1; it still misses sentence 2 on library-2. Water permutations account for two of RRF's four misses. This localizes selection errors, not a causal explanation of the scores. Do not tune weights against these known cases, change caps, omit RRF, or promote partition because it scores best on authored data.

## Decision and next execution

1. Preserve exact accepted technical heads, both drafts. No new benchmark on unchanged commits. Keep original authored compression gate and independent gate separate.
2. PR 24 is a synthetic-only contract prototype, not an evaluator or an authorization mechanism. It verifies caller-supplied digest and fixed byte slots but does not establish real data provenance, consent, reviewer identity/independence or a trusted approval source. Identical review answers may be legitimate; byte collision rejection in the synthetic prototype must not become a real-world rule for determining human independence. No merge into PR 18 or master absent design approval and actual security review.
3. Owner decision is required for the separate public-data route (docs/m05-hosted-public-evaluation-design.md). A general request to continue development is not authorization to disclose real source texts or human annotations. Exact source edition/rights and both reviewers' publication consent must be recorded before any such disclosure. Existing private CLI guard stays unchanged. If public disclosure is not acceptable, retain private evaluation with separately approved compute.
4. Freeze three works, two genres, six chapters, extraction bounds, rubric, candidate and model before predictions. Two actual readers independently complete unchanged rubric. No generated labels, no fabricated consent. Preserve original limits and 80% per-work resolved fraction, precision and recall, minimum 12 agreed-important spans and no macro F1 regression. Respect separate compression comparison and all original gates. Review selection-cap feasibility after frozen labels only, without directing label counts or changing excerpts.
5. On explicit approval of public-only design, review and implement isolated evaluator parity, strict approved manifest trust anchor, protected-ref binding, pinned dependency/model assets, negative tests and sanitized aggregate reporting. Run actual public evaluation only after rights and independent review prerequisites. Evaluate candidate changes on separately frozen evidence; if failure persists, pre-register a new candidate and compare without changing the original thresholds. Squash only after all required technical and quality checks; otherwise HOLD.
6. M06b remains dependent, M07-M09 quality blocked, M10 deferred. No production claim.

All counts above describe the exact heads only. This document adds evidence interpretation and acceptance decision criteria, not code or new inference.
