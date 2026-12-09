# Repository Consolidation & Modular Integration 1.0 — 2026-12-09

## Latest integration checkpoint — M03 accepted, M04 preparation (2026-12-09)

M03 PR #6 squash merge c1ad4e4 on master, independently accepted head 6b0a047. Identical Git tree; single parent b40faea. All eight workflows and 26 jobs passed. CI 48240789902: 469 passed, one skipped; DR 48240789849: 26 passed, four collections. Security 48240789873: history/current zero findings. Ubuntu 48240789776: 12 model comparisons and 26 recovery tests, no high or critical scan findings. Ordinary mixed 48240790028: all three sizes passed. Sustained 48240789777: four profiles passed. Transport 48240789872: all six jobs passed. Transaction optimization 48240790011: all three passed. Refresh time ratios 0.2951, 0.3779, 0.4285 at 10k/50k/100k; read p95 fell from 372 to 211, 1672 to 1058, and 3972 to 2585 ms respectively. Qdrant server 1.20.3/client 1.20.0. The prior ordinary 100k timeout did not recur, but intermittent transport root cause remains unproven. Default transport and retrieval remain unchanged; no runtime changes, no production approval. Archive remains intact.

Post-merge master CI 48247435028 and security 48247434996 were running at verification. Do not stage M04 implementation or merge another module before both master checks pass.

### M04 Knowledge Library 2.0 — dependency preflight

- Core candidate: knowledge_catalog, index_outbox, knowledge_ingestion, knowledge_rag_sink, knowledge_recovery.
- Six test files: catalog, outbox, sink, ingestion, recovery and catalog scale.
- Three benchmark scripts: catalog scale, vector batch and real BGE-M3 lifecycle.
- Existing shared dependencies checked by Git blob identity: AdvancedRAG, DocumentLoader, LibraryManager, embeddings, IndexJournal, VectorStoreManager, real concurrency runner, mixed runner, retrieval load runner, operations evaluator and test fakes. All eleven match the archive exactly.
- No overlay of existing runtime or security configuration is required by this static dependency review.
- Preserve the legacy LibraryManager; explicit migration only, never overwrite the source.
- Domain router depends on intelligent_router; defer it and its tests to M08. Book graph belongs to M06.
- Preserve archived catalog acceptance workflow: service-backed functional tests, catalog/outbox at 10k/50k/100k, vector batch at 1k/5k/10k and real BGE-M3 lifecycle.
- Require exact candidate CI, security and existing applicable regression gates; check workflow trigger completeness.
- Verify authenticated backup, migration dry run, receipt reconciliation, journal integrity and partial-loss recovery. HMAC authentication is not encryption or anti-rollback. No coordinated production snapshot claim.
- No automatic migration, default switch, purge or production approval. Static closure is preliminary; independent CI must confirm runtime behavior.

| Module | Current state |
|---|---|
| M01 | Merged and post-merge verified |
| M02 | Merged and post-merge verified |
| M03 | Merged; master regression pending |
| M04 | Dependency preflight; implementation not yet staged |
| M05–M06 | Waiting on dependencies |
| M07–M09 | Model quality blockers |
| M10 | Planned |

Earlier entries are historical snapshots. This checkpoint supersedes older statuses.


## M03 integration acceptance — 2026-12-09

- M03 accepted on 6b0a047, PR #6, against b40faea.
- All eight workflows and 26 jobs passed. Only nonmatching matrix branches of transport A/B were skipped.
- CI run 48240789902: 469 passed, one skipped and one warning on Python 3.12.
- Recovery run 48240789849: 26 passed. Security run 48240789873: zero remaining history and current findings.
- Container compatibility run 48240789776 passed.
- Transaction optimization run 48240790011 passed all three sizes. Refresh ratios: 10k 0.29506; 50k 0.37794; 100k 0.42852.
- Read p95 in milliseconds: 10k 372.43 to 211.21; 50k 1671.86 to 1057.84; 100k 3972.44 to 2585.01.
- At 100k, wall time 97.60 to 76.69 seconds; 400 reads, 15 upserts and five deletes per mode; no reported failures.
- Ordinary mixed run 48240790028 passed all three sizes. Sustained run 48240789777 passed all four profiles.
- Transport run 48240789872 passed six variants, including matched ordinary 100k under both modes. No recurrence in this acceptance cycle; intermittent transport root cause not established.
- Keep default transport and runtime retrieval defaults unchanged. No production approval or claim of permanent stability.
- Squash merge created c1ad4e4 on master. PR #6 verified merged; master identical to squash.
- Three integration commits and 140 distinct changed paths over the original baseline.
- Post-merge CI 48247435028 and security 48247434996 were in progress at verification.
- Preserve archive and original draft PR.

## M04 preparation — Knowledge Library 2.0

- Wait for M03 post-merge master checks before staging implementation.
- Scope: catalog, outbox, ingestion, RAG sink, recovery, scale and real-model lifecycle.
- Archived workflow contains eight jobs: catalog regression, three catalog-scale sizes, three vector batch sizes and real-library BGE-M3.
- Preserve catalog 10k/50k/100k, vector batch 1k/5k/10k, real BGE-M3 and pinned Qdrant acceptance.
- Preliminary import review: catalog/outbox independent; ingestion uses document loader and classifier; sink uses outbox and ingestion; recovery uses catalog and ingestion.
- Shared document loader, library manager, AdvancedRAG, core initializer and package manifest match archive.
- The real and vector-batch benchmarks depend on the now-integrated mixed writer profiler.
- Domain router imports intelligent_router. Defer knowledge_domain_router and its tests to M08 or a separately reviewed integration when its dependency is accepted; do not transplant blocked router code into M04.
- Verify complete imports, transaction replay, failed indexing recovery, backup/restore, source identity and ingestion safety before staging.
- Keep existing library behavior unless migration is independently verified. No production storage migration or default promotion.
- Require fresh applicable standard CI, security, recovery, catalog, mixed rollback, scale and real-model gates. No reduced workloads or weakened thresholds.
- M04 planning only until master post-merge acceptance.

| Group | Current state |
|---|---|
| M01 | Merged; post-merge checks passed |
| M02 | Merged; post-merge checks passed |
| M03 | Merged; post-merge checks pending |
| M04 | Dependency audit and preparation |
| M05–M06 | Waiting on dependencies |
| M07–M09 | Model quality blockers |
| M10 | Planned |


Status: M01 accepted after merge; M02 merged with post-merge checks pending. M03 preparation. No production approval.

## M02 integration acceptance — 2026-12-09

- M01 master regression accepted on ecde6ba.
- M02 accepted on 443497c, PR #5. All eight workflows and 17 jobs passed.
- CI run 48230010756: 457 passed, one skipped, one warning on Python 3.12.
- Recovery run 48230011060: 26 passed.
- Security run 48230010714: history and current scans reported zero findings.
- Quality run 48230010902: exact BM25 score/top-10 parity. Operations recall and evidence recall 1.0 on the 32-case synthetic fixture.
- Guarded load run 48230010716: 10k, 50k and 100k passed. The original unguarded comparison at 100k failed and remains explicitly reported.
- Real-model concurrent retrieval run 48230010726 passed.
- Retrieval-only transport A/B run 48230010715 passed both modes. This does not establish mixed workload stability.
- Ubuntu compatibility run 48230010797 passed.
- No default promotion or change to transport settings.
- Squash merge created b40faea on master. PR #5 confirmed merged.
- Master now contains two integration commits over the original baseline, with 129 distinct changed paths.
- Push CI run 48232430279 and security run 48232430307 were in progress at verification.
- Archive and original PR remain preserved. No production approval.

## M03 preparation

- Post-merge master checks passed; stage M03 for independent acceptance.
- Source evidence: archived ea95934, ordinary mixed run 48218440857.
- At 100k, guarded mixed workload failed with a Qdrant response-handling error caused by a read timeout. Both smaller sizes passed.
- Sustained mixed run 48218441016 passed. Prior intermittent failures remain relevant.
- Review worker settlement and cleanup diagnostics, transaction rollback, Qdrant compatibility and the archived mixed profiler tests.
- Extract the mixed benchmark, compatibility script, phase profiler tests, four deferred settlement tests and applicable workflows.
- Restore mixed transport A/B alongside the already accepted retrieval-only probe. Defer advisory cache unless its dependency closure is independently verified.
- Keep original load, cycle, worker and reader matrices. Do not add hidden retries, relax thresholds, or promote an unproven transport mode.
- Require transaction optimization A/B, ordinary and sustained mixed workloads, transport comparison, rollback and existing applicable regression gates.
- Investigate intermittent transport errors using bounded sanitized diagnostics and matched workloads; root cause not established.
- M04 and later modules remain deferred. This is planning only, not implementation acceptance.

| Group | Current state |
|---|---|
| M01 | Merged; post-merge checks passed |
| M02 | Merged; post-merge CI and security passed |
| M03 | Independent acceptance candidate; mixed stability unverified |
| M04–M06 | Waiting on dependencies |
| M07–M09 | Model quality blockers |
| M10 | Planned |



## Current integration status — 2026-12-09

- M01 merged via PR #4 as ecde6ba on master. Ten PR commits became one.
- Accepted candidate 79d091c: all four workflows and ten jobs passed.
- CI run 48225527549: 390 tests passed, one skipped, one warning on Python 3.12.
- Recovery run 48225527534: 26 tests passed.
- Quality run 48225527486: both comparisons passed; NDCG 0.973.
- Retrieval p95: 157 ms without journal, 161 ms with journal; historical baseline 138 ms.
- Security run 48225527509: history and current scans zero after exact reviewed historical exclusions.
- Package audit, both Trivy scans and Bandit reported zero findings. Prompt tests: 17 passed.
- Six new locator regression cases accepted by CI. No new scanner exclusions at this checkpoint.
- No outstanding GitHub review threads or requested reviewers were returned before merge.
- Master verified identical to squash commit; old base comparison shows one commit and 71 files.
- Post-merge push runs 48226542327 (CI) and 48226542265 (security) were in progress at verification.
- Archive and original draft PR #1 retained. No production approval.
- Operational check for example credentials and full runtime model compatibility remain before deployment.

### M02 — preparation only

- Base: merged M01 on master, ecde6ba.
- Historical reference: e0a0bad, seven commits beyond the M01 historical checkpoint 8abd58e.
- The historical comparison contains 56 changed paths; includes Vietnamese operations fixtures.
- Review sparse/compact BM25, document embedding cache, adaptive hybrid and lexical guard together.
- Keep retriever and AdvancedRAG cache reuse interfaces coupled; include their regression tests.
- Compare newer archived improvements, benchmark diagnostics, model manifests and pinned service versions.
- Preserve M01 security, recovery pins, exact historical exclusions and CI behavior.
- Do not overwrite shared files blindly from the archive or revert the M01 security fixes.
- Require standard CI, security, recovery where applicable, real retrieval quality and 10k/50k/100k load.
- Require real-model concurrent retrieval and integrated container compatibility if their dependencies are included.
- Preserve legacy defaults; no promotion of guarded retrieval without independent gates.
- M03 mixed workload remains separate and blocked by intermittent transport failures.
- Post-merge master checks completed successfully; proceed with independent M02 acceptance.
- This planning update is on a separate branch; master remains at the accepted M01 revision.

| Group | Current integration state |
|---|---|
| M01 Security / transaction / recovery | Merged; post-merge CI and security PASS |
| M02 Retrieval performance | Independent acceptance candidate |
| M03 Transaction optimization / mixed workload | Blocked by transport instability |
| M04 Knowledge Library | Waiting on prerequisites |
| M05 Book semantics / summary / deep reading | Waiting on prerequisites |
| M06 Knowledge graph | Waiting on M05 |
| M07 NLI | Blocked by quality and independent labels |
| M08 Router | Blocked by reasoning quality |
| M09 Local generation | Blocked by generation quality |
| M10 Cross-book reasoning | Planned |


Historical sections below retain prior acceptance evidence.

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


## M01 independent dependency and acceptance audit — 2026-12-09
Exact initial candidate be927d80a05a71f4f20e9a0ae2fa3b23be355c1b, master 4459ee1dc75169828490e0826e37813724852d16, archive ea95934ce3444019d3268f8ae04604bed4ad7013. PR #4 draft; 69 changed files before repair. Archive ref independently confirmed identical to source; no history rewrite, ref deletion or master update.

Compared Git blob identity of all 24 changed runtime source files between M01 and archived source: 21 byte-identical, three different. API app/jobs/body limit, all three auth modules, transaction journal, Markdown index, DR/encrypted backup, vector store, RAG security, cross-story/document-card/graph/multimodal helpers, monitoring, UI/cache unchanged from archive. Backup operations differs solely by an unused pathlib.Path import, confirmed by exact text equality after removing it; restore archived blob. Retriever differs in later BM25/adaptive/lexical coverage features (imports compact_bm25, sparse_bm25, adaptive_hybrid, lexical_coverage); advanced_rag differs in passing previous BM25/token/frequency caches to retriever. Keep both historical versions together in M01, move paired changes and their tests/dependencies to M02; no unsafe file-only overlay. No complete dynamic import analysis or future module closure claimed. Dependency manifests pyproject.toml and requirements.txt, Dockerfile, Compose, security workflow, smoke, inventory and the inspected security, transaction, DR tests are exact archived blobs. Existing pyproject extras recovery cryptography/httpx, api, qdrant, local-models and dev cover the declared M01 test installs; resolved transitive dependency security still requires fresh audit. Recovery workflow used floating qdrant:latest, restore exact archived pinned digest for source and target; no other workflow change. Full container model-concurrency suite remains later dependent; M01 recovery host tests do not replace that gate.

Initial independent CI 48220569697: Python 3.11/3.12/3.13 PASS, Python 3.12 384 passed, 1 skipped; lint FAIL sole F401 backup_operations.py:13. DR 48220569752: 26 passed, four restored collections, synthetic backup 0.137s / restore+validation 5.544s (floating image, superseded by planned pinned revalidation). Security 48220569724: static and prompt PASS, current tree 0, full history 7, secrets job FAIL; Docker/quality pending at first inspection. No merge on these results.

PR #3 remains draft, exact head 172ec452b6aa3d219956c3d2b4dee76d77b298a0; its recorded owner disposition classifies all seven historical locators as non-credentials and its Security run 48213792726 reports history 0/current 0, with all four jobs PASS. Stage exactly the seven unique commit:path:rule:line entries from that PR and the matching owner-disposition document on M01 repair candidate, without editing any scanner rule/path/threshold. This is scoped reuse of recorded classification, not independent verification of deployed credentials or a claim of fresh M01 acceptance. No broad allowlist, no history rewrite. Confirm deployments do not use either example placeholder as a live API key before production. If owner record is disputed, remove the relevant exclusion and require credential rotation; do not merge blocked module. Require exact new M01 scan and all other gates, review applicability of owner evidence, compare master/PR head and confirm independent acceptance before sequential squash. Preserve PR #3, issue #2 and archived refs; no closing issue or merge on basis of PR #3 alone.

M01 repair staged on integration/m01-acceptance-repair-v1; base remains M01 candidate. Avoid interrupting active PR #4 gates; reconcile via expected-head fast-forward only after initial runs finish or explicitly record superseded results. Keep M02–M10 queued behind dependency-closed M01 and post-squash master validation. No module merged yet.


## M01 initial acceptance complete; repaired candidate revalidation
Initial M01 at be927d8: two of four workflows passed.
- DR run 48220569752 and Quality run 48220569748 passed.
- CI run 48220569697 failed only lint F401. All three Python versions passed.
- Python 3.12: 384 passed, one skipped. DR: 26 passed across four collections.
- Quality: recall 0.979; NDCG 0.973; evidence recall 0.909 with and without journal.
- Earlier baseline p95 138 ms; candidate 211 ms; journal 216 ms. Preserve latency evidence for M02.
- Runtime job 148019381415 passed. Both Trivy scans and package audit reported zero findings.
- Production Compose smoke checks and restart persistence passed.
- Initial historical scan reported seven findings; current scan reported zero.
- Repair included the archived lint correction, pinned DR services and seven owner-reviewed historical exclusions.
- Original archive and master remained unchanged. Fresh checks required.


## M01 second independent acceptance — fdb3339
- Four workflows finished. CI, recovery and quality passed; security failed.
- CI run 48222734085: lint and all Python jobs passed. Python 3.12: 384 passed, one skipped, one warning.
- Recovery run 48222734107: 26 passed in 3.11 seconds with pinned services.
- Quality run 48222734091: both comparisons passed. NDCG 0.973 unchanged; p95 253 ms without journal, 236 ms with journal. Earlier baseline 138 ms. Track latency in M02; unchanged gates.
- Security run 48222734106: static analysis, prompt regression and Docker security passed. Package audit and both Trivy scans reported zero findings.
- Secrets job 148026739624: two historical and two current detections, both from identical acceptance prose in the two plan documents. Reviewed exact historical lines and current lines; they contain test metrics, workflow identifiers and plain status prose, not credentials. Reflow current prose; add only two exact historical locator exclusions. Seven prior owner-reviewed exclusions unchanged. No current-tree exclusion, rule change, path waiver or history rewrite.
- Locator inventory failed on the fixed container mount prefix. Normalize current-tree paths under /repo only; reject other absolute paths, traversal and empty locations. Historical paths must remain relative. Six regression cases added; CI pending.
- M01 remains draft until fresh exact-head CI, recovery, quality and security pass. No merge. M02 remains queued. Retain operational placeholder check before deployment.

## M02 independent acceptance candidate

- M01 master post-merge CI 48226542327 and Security 48226542265 passed.
- All eight post-merge jobs passed. Master remains ecde6ba.
- M01 is merged and its post-merge regression is accepted.
- M02 uses archived source blobs for the coupled retrieval modules.
- Include prefix compact BM25, cache, adaptive and lexical guard tests.
- Include the full Vietnamese operations fixtures.
- Include real BGE-M3 concurrency and the full Ubuntu compatibility gate.
- Pin the CI Qdrant service to the existing recovery service digest.
- Preserve M01 security workflow, fingerprint file and recovery workflow.
- Preserve legacy runtime defaults and original retrieval quality thresholds.
- Quality workflow excludes only the later cross-book matching step.
- Transport A/B covers retrieval only; sustained mixed workload belongs to M03.
- Three transport tests retained; four mixed cycle tests deferred to M03.
- Advisory benchmark evidence cache recording is deferred to its own module.
- M02 has no fresh acceptance results yet. Do not merge before all checks pass.
- No production approval. Archive and original draft PR remain intact.


## M03 independent integration candidate

- M02 master CI and security passed. Both push runs completed successfully.
- M01 and M02 remain merged and post-merge verified.
- Candidate based on master b40faea and the M03 planning branch.
- Restore archived mixed runner and compatibility script without source edits.
- Restore archived profiler and all seven transport/settlement tests.
- Restore ordinary mixed, sustained mixed and transaction A/B workflows.
- Retain the three ordinary sizes and four sustained matrix combinations.
- Retain the three optimization comparisons and their original thresholds.
- Expand transport A/B to include the previously failed ordinary 100k case.
- Ordinary comparison uses one cycle, four workers and 80 reads per mode.
- Transport A/B now has six jobs. No retry or default transport change.
- Each job uses a pinned isolated Qdrant service and new collections.
- This is a matched workload comparison across separate hosted jobs.
- It is not a repeated same-runner paired experiment or proof of causality.
- Advisory result-cache recording stays deferred, as in M02.
- All existing runtime code and security/recovery manifests remain untouched.
- Require all triggered applicable gates plus retained failure diagnostics.
- Do not merge on partial results or infer stability from a single rerun.
- If any mixed or transport job fails, retain the blocker and investigate.
- No production approval. Preserve the original archived development history.
