# Repository Consolidation & Modular Integration 1.0 — 2026-12-09

Status: active, staged acceptance only. No production approval or merge yet.

## Immutable source and scope
- Main base: 4459ee1dc75169828490e0826e37813724852d16.
- Archived integrated source: ea95934ce3444019d3268f8ae04604bed4ad7013; archive/pre-consolidation-2026-12-09. 171 commits, 427 changed files (98 src, 109 tests, 72 scripts, 65 evals, 52 docs, 21 .github, 2 deploy, 8 root).
- PR #1 remains draft; its ongoing CI is not interrupted. At audit: 14 passed, 4 failed (NLI, local generation, mixed read/write, Security), Router queued. Archive is a ref, not a backup outside GitHub.
- Historical milestone audit vs master: e85eb6f = 3 commits/14 files; 8891f64 = 5/21; 8abd58e = 17/63; e0a0bad = 24/112. GitHub compare caps file listing at 300 on large comparisons; 427 count from full PR file list.
- First candidate uses complete tree of 8abd58e, not a path-only cherry-pick, preserving the coupled transaction/recovery APIs and tests. Overlay current Ubuntu Dockerfile, Compose, dependency manifests, security workflow, security scripts, locator tests and security docs from archived head. Do not treat historic acceptance or current whole-branch success as candidate acceptance. Old Debian comparator is manual only, not production fallback.
- Standard CI trigger adapted to run once on pull_request and on master pushes, with same lint and Python matrix/tests; old quality and recovery gates preserved. Current full integrated container model/concurrency gate depends on later retrieval benchmark infrastructure; run it before production or when those dependencies are integrated; current security workflow is unchanged, including full-history Gitleaks --all. No scanner exclusions or security waivers.
- No latest shared runtime source overlay: compare subsequent changes (including auth, API, vector store and RAG), identify missing security fixes and dependency closure before merge. Current runtime manifest and old source compatibility unverified; historical docs may describe earlier versions. Do not deploy candidate.

## Dependency-based integration queue
| Group | Scope and dependencies | State |
|---|---|---|
| M01 | Security hardening + transaction journal + disaster recovery, shared API/vector store, dependencies, runtime security | Draft extraction; fresh CI/security/recovery/quality and security parity review required |
| M02 | Sparse/compact BM25, embedding cache, adaptive retrieval, lexical guard, real concurrency; requires M01 shared interfaces | Planned; exact dependency closure and guarded load quality |
| M03 | Transaction optimization and mixed/sustained load; requires M01/M02 | Blocked: intermittent read/write transport failures |
| M04 | Knowledge Library, catalog, outbox, sink, recovery; requires M01–M03 interfaces | Planned; mixed write and replay integrity required |
| M05 | Hierarchical book semantics, identity, summary, evidence and review | Planned; inspect core/book exports and dependencies on M02/M04 |
| M06 | Graph persistence/index/query, entity resolution, cross-book reviewed relations | Planned; depends on M05 and shared source identity |
| M07 | Multilingual NLI and locked/bounded scoring | Blocked: model gates fail; independent labels absent |
| M08 | Intelligent Router, budget, model selection and evidence adapters | Blocked: quality gates; depends on retrieval/NLI interfaces where used |
| M09 | Local generation and abstractive synthesis | Blocked: real-model acceptance; depends on M05/M07 where used |
| M10 | Automatic alias/relation inference, cross-book synthesis, deep review | Planned; depends on independently validated reasoning and book quality |

Group boundaries provisional, not independently verified beyond first historical checkpoint and overlay inspection. Re-evaluate each diff and imports, shared files, packaging, fixtures, workflows, runtime behavior before staging next group. Avoid arbitrary path-only extraction. Do not split shared transaction/recovery API to meet file-count targets.

## Merge gate
For each group: exact candidate and base SHA, full diff review, dependency closure, fresh applicable non-skipped required tests/quality/security gates, rollback evidence, no unresolved applicable blocker, no changes since acceptance. Check actual master head immediately before squash; if changed, refresh candidate and revalidate. Keep previous source branch archived; no force push, no history rewrite, no auto-merge. After squash, validate master and build next candidate on the new master. Do not reopen the old giant PR for merge; retain it for history until residual migration is verified. Historical Gitleaks findings are repository-wide: verify each, rotate real credentials and use exact justified fingerprint exclusions only after owner evidence, never suppress by squashing. Require production acceptance separately from module acceptance. Use GitHub-hosted runners and stage one group at a time.

## Initial checkpoint
- Archive created, original PR preserved.
- M01 candidate prepared; independent acceptance pending. No module merged.
- Master Plan on this candidate includes historical evidence from integrated branch, not claims that those modules are present or accepted in M01. Master remains unchanged until gates pass.
