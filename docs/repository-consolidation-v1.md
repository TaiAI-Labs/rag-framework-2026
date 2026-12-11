# Repository Consolidation & Modular Integration 1.0 — 2026-12-09

## PR #22 10k retrieval transport diagnostic merged — 2026-12-11

- Exact candidate dd800cfdf15a2f387c4d15068a281b45a0bade26 on 508040e: 6/6 workflows, 14/14 jobs, no skipped steps. Standard CI 48714308116 Python 3.12 job 149744946776: 666 passed/1 skipped/3 warnings. Retrieval diagnostic 48714308296 and 100k regression 48714308114 both arms passed; security, container, disaster recovery passed. No outstanding review threads. Squash merged #22 as bcbf04785bd9e49da1be14634e6e59479a400d2f; live master and all seven changed blobs verified identical to accepted head. Postmerge CI 48717585549 and Security 48717585616 in progress at inspection; require both before further integration.
- Independently downloaded four artifact ZIPs and verified SHA-256 against GitHub API metadata: 10k default 16487383281 (0cd4b755739ad945f0e0e67e20b1afff4fef459dea6a71cf29d37ce2aa454185), no_keepalive 16487089250 (e41279a0b380425e8c6193b652d7366611c7804618313e343856f718179648dc); 100k default 16488405025 (715ba4b1e1bc904be929b6e3d444bcb15670114231850fb8834bbd4ffe1dd814), no_keepalive 16486819655 (b83387b2fa740411b3a0e16334a3438d711767ba9bab4696d2b343bc76f45f97). All six expected files each, benchmark and collector exit codes 0, no failures. 10k each 1280 measured queries (four modes x four levels x80), zero invalid, guarded recall 1.0 at all levels, original comparison passed. Default 20-worker legacy_guarded->combined_guarded p95 250.891->95.668 ms, no_keepalive 330.503->145.702 ms. Each arm 1920 HTTP 200 server records including warmup/diagnostics; max .042749s/.036658s, zero >=5s. Resource TSV 5/7 samples, no unavailable marker.
- 100k each guarded/optimized 400 reads/15 upserts/5 deletes, five cycles, eight workers, all passed. Default read p95 3666.691->2244.647 ms, write/verify 4187.867->2458.659 ms, refresh ratio .397264. No_keepalive read p95 4337.872->3429.588 ms, write/verify 5475.182->4209.510 ms, refresh ratio .511860. Each arm 840 HTTP 200 records, max 1.434836s/1.919679s; resource samples 32/47, no unavailable marker. Total 5520 server records, zero >=5s and 91 resource samples. Separate hosted runners, observer overhead, no per-request correlation or proof of client receipt, causal fix or transport superiority. Preserve original EBADF and ReadTimeout evidence; #21 and #15 stay open. No default, retry, timeout, workload, gate or runtime change.
- M05b #18 exact 13af2fd previously 14/14 latest attempts, 931 tests and 63 protocol tests; original compression false, independent holdout unverified. Now master advanced: wait for accepted push CI/security, then reconcile preferred candidate if necessary preserving all diagnostic changes and prior history. Do not rerun alternate PRs or merge on technical success alone. Issue #9 preliminary rights screening is not source/edition approval, frozen corpus, two actual blind readers or approved private compute. M06b dependency gate and M07–M09 quality blockers unchanged, M10 deferred. No production approval. Documentation checkpoint on audit branch, separate from tested master.


## M05b exact-head semantic artifact audit — 2026-12-11

- Semantic artifact 16485267409 independently downloaded and ZIP SHA-256 verified against GitHub metadata: 8032a5f578bff92736d6e3908ffda217f733b86a5fd7a8d02f794f2c844ef55e. It contains book-semantic.json with complete=true, structural benchmark passed=true, 24/24 lexical hits, 24/24 semantic hits and 12/12 overview hits across the authored 3-book/12-chapter fixture; pinned model BAAI/bge-reranker-v2-m3 revision 4fbe71308d6800b0dc717b8c148c8d399deb909d.
- Compression diagnostic in same artifact: known semantic_global 10/12, hybrid RRF 8/12 (failed), semantic_partition 11/12; later-authored fixture each method 12/12. Shared scorer: 48 pairs, 1192 input tokens, 3689.44 ms. Aggregate compression_comparison.passed=false, semantic_verified=false, production_approved=false, independent_holdout_verified=false. Do not promote partition method from disclosed authored cases or tune against known labels. These figures are diagnostic only, not independent book acceptance.
- Exact-head workflows remain 14/14 and jobs 29/29 success; Standard CI 931 passed/1 skipped/3 warnings, review protocol 63 passed. Retrieval 10k rerun passed; original EBADF failure preserved. Master 508040e unchanged. PR #18 remains draft because owner-approved sources/rights, actual two independent blind reviews, private local execution and original quality gates are outstanding.

## M05b latest exact-head recovery and rights screening — 2026-12-11

- Exact head 13af2fd on master 508040e: 14/14 latest workflows pass after targeted 10k retrieval rerun; CI 931 passed/1 skipped/3 warnings, review protocol 63 passed, semantic 45 passed. Original compression quality comparison remains failed; no independent holdout.
- 10k original failure artifact 16483704100 preserved; targeted successful rerun artifact 16486462932 verified. 1280 queries across four modes/four concurrency levels, zero invalid, original comparison passed; guarded recall 100% across all levels. Same-head recovery does not prove EBADF root cause; Issue #21 open, Issue #15 distinct/open. No transport/default/timeout changes.
- Preliminary legal screening documented in docs/m05-real-book-source-plan.md and Issue #9: Vietnam ordinary literary copyright term life +50; likely underlying works' economic-rights terms ended for authors deceased 1953/1958, subject to exact authorship and no special category. Exact Wikisource page tags, edition and transcription/editorial rights not verified. Retain attribution and moral rights; owner must approve and freeze source privately.
- Keep PR #18 draft. Two actual independent blind readers, private local evaluation, unchanged quality gates and source/rights approval remain outstanding. No M05b merge, M06b bypass or production approval.

## M05b exact-head technical recovery; EBADF evidence retained — 2026-12-11

- PR #18 exact 13af2fda4fd5a6cc563221f28268ed7bd5afcbe2, master 508040e. Retrieval run 48708795986 attempt 2 completed success; retry 10k job 149735908189. All 14 workflows now successful at latest attempts (initial 13/14; original failure remains explicit). CI 931 passed/1 skipped/3 warnings, protocol 63 passed; old quality gate still false, no independent holdout. Transaction 100k passed, read p95 4402.70->3365.96 ms, refresh ratio .511763.
- Independently downloaded artifact 16486462932 and verified ZIP SHA-256 d34babbd4a1a088a8efdd5269024201cb61768d89dc22980ffa8fa9012d66663. Report passed=true, failures=[], original_comparison_passed=true. All four modes x four worker levels x80 = 1280 queries, zero invalid; both guarded modes recall 1.0 at every level. 20-worker legacy_guarded read p95 455.325->combined_guarded 189.492 ms. Default transport unchanged. Original failed artifact 16483704100 retained with distinct SHA-256. Successful same-head retry establishes recovery for this attempt, not permanent fix, causality or production reliability.
- Concurrent sessions opened #20 and #21 for the same EBADF incident. Keep #21 canonical (already referenced in planning), posted verified retry evidence in comment 7609629193, cross-referenced and closed #20 as duplicate (not resolved). Keep #21 and distinct #15 open. No full rerun, no runtime change, no new candidate commit. Branch-head guard prevented overwriting concurrent planning checkpoint; this adds recovery evidence only.
- Issue #9 independent owner rights/edition, two actual readers and approved private compute absent; original RRF/compression gate remains false. Keep #18 draft despite technical recovery. M01–M04 full; M03+/M05a/M06a/M06a+ accepted; M05b, M06b, M07–M09 quality/dependency blocked; M10 deferred. No production approval.

## M05b metrics regression passed; new 10k retrieval transport failure — 2026-12-11

- Live PR #18 exact 13af2fda4fd5a6cc563221f28268ed7bd5afcbe2 against master 508040e: initial attempt 13/14 workflows passed; retrieval-load 48708795986 failed at 10k only, 50k/100k passed. Standard CI 48708795939 Python 3.12 job 149726598191: 931 passed, one skipped, three warnings. Review protocol 48708795980 job 149726597406: 63 passed, confirming three new compression metrics regressions. Semantic 48708795926 job 149726597705: 45 passed, sections 24/24, overview 12/12, partition diagnostic true, aggregate compression false, independent_holdout_verified=false. Transaction A/B all three scales passed. No change to ranking, caps, quality thresholds or runtime.
- Failed 10k job 149726598245: combined_guarded mode at query_level_20 (broad route), elapsed 45.529574 ms, Qdrant REST query_points -> ResponseHandlingException -> httpx/httpcore.ReadError [Errno 9] Bad file descriptor. Downloaded and inspected original artifact 16483704100, load-10000.json, locally computed ZIP SHA256 149119013a6f0f3ab54801774363451c2e441cc5fde6d7531c1cff554e99f6d9. Completed legacy/combined/legacy_guarded reports had all four worker levels and zero invalid results; 20-worker recall .95/.9625/1.0 and p95 217.297/95.335/222.340 ms respectively. No completed combined_guarded result; do not evaluate its quality or performance as passed. Transport default REST, qdrant-client 1.20.0/httpx 0.29.0/httpcore 1.0.9/langchain_qdrant 1.1.0. Previous commit delta exactly compression code/test and three docs, no retrieval changes. This establishes transport failure, not its root cause or a proven regression.
- Opened Issue #21 https://github.com/TaiAI-Labs/rag-framework-2026/issues/21 to distinguish EBADF from #15 ReadTimeout, preserving original evidence. Concurrent rerun already initiated; no duplicate dispatch. Latest job snapshot: [{"id":149735908189,"name":"server-load (10000)","status":"in_progress","conclusion":null},{"id":149735910409,"name":"server-load (100000)","status":"completed","conclusion":"success"},{"id":149735910972,"name":"server-load (50000)","status":"completed","conclusion":"success"}]. Require exact-head report before considering technical recovery; a successful retry is not proof of cause/fix. If recurrent, inspect ownership/close ordering and matched bounded transport experiment at exact 10k workload. No retry inside benchmark, no timeout/transport/gate relaxation.
- Keep #18 draft; Issue #9 unchanged, independent source/rights, two readers and approved private compute missing, original compression gate false. M06b dependency and M07-M09 quality blockers unchanged. Master 508040e unchanged; this checkpoint only updates audit branch, preserving tested candidate. No production approval.


## Reconciled M05b acceptance verified; quality hold — 2026-12-11 10:46 ICT

- Live master 508040e774c275a0ec19a78b1c473f50070d685c unchanged; preferred draft PR #18 exact 74de88fcddd92a6308f290f21e324a3975b6ee32 mergeable technically. All 14 workflows and 29 jobs completed successfully, zero skipped workflow steps. CI run 48588527127 Python 3.12 job 149301639843: 928 passed, one skipped, three warnings; protocol 48588527050 job 149301638807: 60 passed; foundation 48588527056: 71+159+78=308 tests and four benchmarks passed. This verifies combined book candidate and merged Qdrant diagnostic code; not a production-quality approval.
- Independently downloaded semantic artifact 16425142304 (SHA-256 8e35a2d44a6b1ecc9d9e9802e6e3489b7c4034215dccc6cfd90f63911689851b) and 100k transaction artifact 16426281536 (SHA-256 9d64cd9de0845946e5cd9fb3db5af6e04e9da06d0af82f8c1e2f1e4d8be14251); both exact archive digests match API metadata and JSON contents inspected. Semantic run 48588527073: hierarchy 24/24 lexical and semantic, overview 12/12. Known compression lexical/global/RRF/partition 9/10/8/11 of 12; later-authored all 12/12. Shared 48 pairs, 1192 input tokens, 6123.24 ms. Outer hierarchy passed=true but compression_comparison.passed=false, partition_diagnostic_passed=true, independent_holdout_verified=false. RRF misses one important sentence in each of four known cases; two cases cover only two partitions, two cover all three. Partition candidate improves three of those misses but still misses library-2 sentence 2. Do not infer coverage alone solves relevance or tune RRF constants on disclosed fixtures. Reviewed semantic_selection.py fixed equal rank weights and k=60; no new independent evidence justifies changing them. Preserve old gate and all failure evidence.
- Transaction run 48588527046 all three scales passed. 100k artifact verifies both modes 400 reads/15 upserts/5 deletes, failures empty, default transport; read p95 4417.33->3006.82 ms (31.93% reduction), write/verify p95 4929.75->3379.63 ms (31.44% reduction), refresh ratio 0.428586 (57.14% reduction). Issue #15 remains open; no transport/default/timeout change or root-cause proof.
- Issue #9 still two historical comments, no owner-verified source rights/edition, frozen private excerpts, independent human reviews or approved private execution environment. Existing private CLI rejects GitHub Actions; preserve this boundary. Both independent real-book and original compression gates remain mandatory. Next decision requires owner-authorized source/edition/rights, two actual independent readers and an approved private environment, or separately reviewed privacy-preserving public-source evaluation design compatible with hosted compute. Do not upload private labels/text or fabricate reviewers. Do not rerun unchanged candidate or create more generic review tooling. No new code or merge in this checkpoint; preserve exact tested candidate and audit separately. M01–M04 complete, M03+/M05a/M06a/M06a+ accepted; M05b/M06b/M07–M09 blocked, M10 deferred. No production approval.

## M05b reconciled candidate verified; fresh checks pending — 2026-12-10 23:04 ICT

- Master 508040e774c275a0ec19a78b1c473f50070d685c: post-merge CI 48584323590 and Security 48584323723 both completed success; CI Python 3.12 job 149286352026 661 passed/1 skipped/3 warnings. PR #19 technical integration complete. Issue #15 remains open; no root-cause conclusion.
- A concurrent session completed the preferred PR #18 reconciliation as 74de88fcddd92a6308f290f21e324a3975b6ee32 while another prepared a tree. Branch-head guard prevented redundant write. Verified live head/base, both parents c8d87ff and 508040e, tree 58cb922aa7e5dd180d8f71eceb362b6268b01076; 79 paths differ from master, all 77 non-governance candidate blobs preserved, all five non-governance PR #19 diagnostic blobs preserved, zero files lost from either parent. Master/candidate/new blob counts 336/409/411. No duplicate PR, no force push, no runtime or gate change. Master Plan on PR #18 already updated with reconciliation; source plan and other historical audit documents remain on planning branch.
- Fresh exact-head workflows on 74de88f observed: 9 in progress and 5 queued at initial inspection. Old 920 CI/60 protocol/14 workflows remain historical only. Check all exact-head results before any new integration. Issue #9 remains at two prior audit comments; independent reader evidence, authorized exact source/edition and private compute still missing, known original RRF gate remains false. Keep PR #18 draft; no M05b merge/default promotion, M06b/M07–M09 dependency/quality blockers unchanged. No production approval.

## PR #19 server-query diagnostic merged — 2026-12-10

- Exact candidate 6568ca938bbd3b3114de2397919830b8a41cdd43: 5/5 workflows, 12/12 jobs, zero skipped workflow steps; CI 48580359166 Python 3.12 661 passed/1 skipped/3 warnings. Security, container, disaster recovery and diagnostic all pass. Both diagnostic jobs passed eight new parser tests and existing regression suites.
- Diagnostic run 48580359200: default job 149272092063 guarded->optimized read p95 4770.39->3308.16 ms, write/verify p95 5115.37->3807.08 ms, refresh ratio .474139; no_keepalive job 149272092775 read p95 4714.99->3628.54 ms, write/verify p95 5191.59->4334.65 ms, refresh ratio .513156. Each mode 400 reads/15 upserts/5 deletes, 100000 chunks, five cycles, eight workers, no failures. Separate runners; not causal or transport superiority proof.
- Independently downloaded both artifact ZIPs 16422780760 and 16421182932, verified SHA-256 against API digest (ec6da486f61907f045e6ef081de2e447169e4d4007fbaaaf5061b6d9aa834f4e and b3ccc5ff6112795994dc155da64575835c33d2dadac61764928aefea7a8eb303). Both contain exactly six expected files; benchmark and collector exit codes 0. Each summary contains two groups x420 HTTP 200 records (includes verification), zero >=5 s; default group maxima 1.087749/1.230313 s, no_keepalive 2.027716/1.803610 s. Resource TSV has 48/51 samples and no unavailable markers. No per-request correlation or resource-cause inference; production_approved=false.
- Squash merged #19 as 508040e774c275a0ec19a78b1c473f50070d685c; live master confirmed, candidate and merge tree identical a1e686001b0e14645b0da625265d9993c0abcfb2. Only seven diagnostic/test/doc paths changed, no runtime/threshold/timeout/retry/default change. Master post-merge CI 48584323590 in progress and Security 48584323723 queued at inspection; require both before further integration.
- Issue #15 stays open: original eight timeouts and failed artifacts remain; diagnostic now verified, not a production fix. M05b #18 c8d87ff remains draft, prior 14/14 and 920 tests valid only at old head/base; now nonmergeable against updated master. Reconcile after post-merge gates if appropriate, preserve prior head and new master diagnostic files/docs, then fresh exact-head checks. Issue #9 still lacks owner rights/reader/private compute evidence, original RRF compression gate failed. No book merge, no M06b bypass, no production approval. M01–M04 full, M05a/M06a/M06a+ accepted. Update this audit branch separately to preserve tested master.

## M07 evidence-gate failure analysis and external corpus screening — 2026-12-10

- Live check: master 1544c31, #17 d113f05 and preferred #18 c8d87ff unchanged, both 14/14 workflows successful. Issue #9 still has two audit comments only, no verified corpus rights, actual reviewer labels or approved private execution environment. Original M05b compression gate false; preserve both tested heads and M06b dependency hold. Issue #15 now has the Taitv01 seven-success follow-up audit comment; no new failure evidence or causal proof. Default transport unchanged.
- To advance a distinct existing blocker without more duplicate review tooling, inspect archived M07 actual-model failure run 48209658711 job 147982323509 and original V2/V3 fixture blobs at archive ea95934. Candidate 2mil7 V3 31/36 (11 entailment, 12 neutral, 8 contradiction), accepted true 11, false accepted 3; baseline 27/36, true accepted 9, false accepted 4. Candidate V2 regression 27/36 (6 entailment, 12 neutral, 9 contradiction), true accepted 5, false accepted 1. Both fixed candidate gates fail. Four candidate false-acceptance IDs are contradiction cases: cooking_class-1 (participant/companion scope), greenhouse-1 (strict boundary versus equality), solar_installation-1 and v2-textile-1 (reversed comparisons). Baseline also falsely accepts greenhouse and solar cases, plus railway_signal-1 (condition/scope) and weather_station-1 (frequency comparison). These are observed error categories on disclosed authored fixtures, not proven causal mechanisms or population estimates.
- External NLI dataset screening: XNLI Vietnamese test 5,010 pairs has CC BY-NC 4.0; model 2mil7 card states XNLI validation used in training, public test reported in evaluation. ViANLI Vietnamese test 1,000 pairs, 13 news domains, CC BY-NC-SA 4.0, human/machine-in-loop annotation; ViNLI paper describes over 30k human-annotated pairs in 13 news topics, exact data access/license still unverified. No commercial authorization, no guaranteed unseen model data, no real-book equivalence. Do not download or run these under a commercial/production assumption. Sources and prospective research design in docs/m07-independent-evaluation-readiness.md.
- Preserve the existing strict 36-case/12-domain gate (>=10 correct per class, >=10 true accepted entailments, zero false entailments, fixed margin 0.5); no tuning exposed cases or promoting an alternative from a public benchmark. Next M07 research only after permitted dataset/compute: pre-register matched models and new source-disjoint contrastive cases emphasizing condition/role scope, equality boundaries, and directional quantities, with two actual independent reviewers and blind labels, no automatic label generation. Keep original fixed gates and source review as mandatory; no model changes now.
- No new workflows or runtime changes. M05b remains critical path; M06b archive dependency inventory verified, not restored. M07–M09 quality blockers and M10 deferred. Master remains accepted 1544c31; planning-only checkpoint, no merge or production approval.


## M06b archival dependency readiness; M05b acceptance hold — 2026-12-10 22:04 ICT

- Live GitHub check: master 1544c31 unchanged; preferred PR #18 c8d87ff and preserved PR #17 d113f05 unchanged, each 14/14 workflows successful. Prior exact-head evidence: #18 920 CI tests and 60 protocol tests, #17 910 and 50. Both original compression reports false. Issue #9 contains collaborator checkpoint and Taitv01 consolidated acceptance comment referencing 048f8b6; neither supplies owner-approved corpus/rights, independent labels or private-compute approval. Issue #15 no new comments. No quality promotion, merge, duplicate CI or review-tool expansion.
- Advance the dependency planning track without restoring blocked runtime: individually fetched all 23 planned M06b archived paths (9 runtime, 4 CLI/benchmark, 10 tests) and 4 deferred M10 paths at ea95934; all 27 blob identities match prior manifest. Verified 12 identified direct and transitive prerequisite blobs on c8d87ff against the archive; all 12 identical, including conditional imports in claim review. Three entity tests still import the deferred relation fixture; require a test-only extraction and digest/behavior parity, retain all assertions and do not restore M10 merely to satisfy fixture imports.
- Carry verified inventory and preflight into this audit branch; static inspection is not dependency execution, graph quality or runtime acceptance. Preserve M06a/M06a+ accepted structural APIs; no migration or production defaults. After M05b squash and post-merge CI/security, recheck the accepted base and dependency blobs, stage only dependency-closed M06b review/graph/entity scope with original benchmark commands and fresh regression gates. If conflict or missing closure, stop and investigate.
- M05b remains the critical path: owner-approved exact source/edition/rights, six frozen excerpts, two actual independent reviewers, approved private compute (CLI intentionally disallows hosted Actions), unchanged hierarchy and compression quality gates. No invented labels. M07–M09 model gates and M10 dependency gates remain. No code changes or benchmark dispatch in this checkpoint. Four complete module groups plus M05a/M06a/M06a+ verified; no production approval.


## Issue #15 follow-up reliability evidence and M05b hold — 2026-12-10 22:04 ICT

- Rechecked master 1544c3160596d812cbed4131770d7b20001c0fb5 and push CI/Security both successful; #18 c8d87ff and #17 d113f05 unchanged. #18 14/14 workflows still successful. Issue #9 has only prior source identity and consolidation comments, no owner-approved rights, frozen excerpts, actual reviewer labels or private compute approval. Keep preferred #18 draft and #17 preserved. Original compression gate failed. No fresh acceptance or merge.
- Issue #15: re-read complete 100k transaction benchmark job logs from selected existing runs (not a new controlled experiment or exhaustive population). Every regular job below used default transport, 5 cycles, 8 workers, 400 reads, 15 upserts and 5 deletes in each guarded/optimized mode, both passed, failures empty. Values guarded->optimized read p95 ms / refresh ratio:
  - 48358859192 job 148841371364, same-head retry of earlier failed #13: 4560.28->3149.38 / 0.452995.
  - 48468073988 job 148885068184: 4522.85->3415.30 / 0.517150.
  - 48477597050 job 148916887648: 4440.06->3386.68 / 0.498189.
  - 48484949274 job 148941408080: 4696.99->3557.26 / 0.512884.
  - 48492321468 job 148965985026: 4528.04->3398.66 / 0.510162.
- Across these five successful regular jobs only: 4000 reads, 150 upserts and 50 deletes across both modes; median within-job read p95 reduction 24.49% (range 23.72–30.94%), median refresh reduction 48.98% (range 48.28–54.70%). These are medians of paired job summaries, not pooled latency or a failure-rate estimate. Different heads/runners; selected successes cannot quantify recurrence probability. Original failure job 148499516337 remains in ledger.
- Separate diagnostic PR #16 run 48467968387: default job 148884724168 and no_keepalive job 148884724456 both passed with full workload; read p95 3281.95->2073.16 and 3407.97->2184.81, refresh ratio 0.394203 and 0.404387 respectively. Different runner conditions, do not pool with regular runs or infer causality. Resource TSV not independently inspected. All seven reviewed successful jobs total 5600 reads, 210 upserts and 70 deletes; not a production stress guarantee.
- Maintain default transport, timeout, gates, rollback/integrity checks. Do not close #15 or launch blind reruns on evidence of these successes. On a new timeout preserve exact head/run/job/attempt and failure artifacts, compare cycle/lock/transport/resource evidence using merged diagnostic tooling and isolate matched repeated experiments if required. This audit adds no runtime change. M05b still blocked on #9 and original RRF, M06b dependency blocked. Four full original groups and M05a/M06a/M06a+ accepted. Documentation checkpoint only, no production approval.

## M05b acceptance consolidation and owner handoff — 2026-12-10

- Exact PR #18 c8d87ffeb92a9b930e92c106d16ca383afe6a295 on master 1544c31: 14/14 workflows, 29/29 jobs passed, no skipped workflow steps; CI 48492321408 Python 3.12 job 148965984777: 920 passed, one skipped, three warnings. Independent protocol 48492321552: 60 passed. Foundation 48492321331: 71+159+78=308 tests and all four benchmark commands passed. Semantic 48492321477: hierarchy sections 24/24, overview 12/12; 48 shared pairs, 1192 input tokens, 6017.93 ms combined. Known lexical/global/RRF/partition 9/10/8/11 out of 12; later-authored all 12/12. Original aggregate compression remains false, partition diagnostic true, independent_holdout_verified=false. No new quality claim or threshold change.
- 100k transaction run 48492321468 job 148965985026: both modes passed, failures empty, read p95 4528.04->3398.66 ms, refresh ratio 0.510162. All three transaction scales passed. Issue #15 remains open; no root-cause conclusion or transport promotion.
- Parallel PR #17 advanced to d113f05aa291acd96ed17e31d8b651514c9f52bb (14/14, 910 CI, 50 protocol, per prior audit). Both exact trees have 409 blobs; direct recursive-tree comparison found 399 identical paths and 10 differing paths confined to review handoff/CLI/tests, its workflow and governance docs. No retrieval/graph/model code difference. Prefer #18 as the single next working candidate because it freezes the explicit compression plan/digests and all method caps before review and preflights every work before export; #17's explicit common-rubric declaration remains an operator requirement and its exact tested head is preserved. This supersedes the earlier #17 canonical preference for future work only, not its acceptance evidence. Do not merge both, close historical branches, force-push, or launch duplicate workflows. No code change needed for this decision.
- Issue #9 comment 7578128237 is a source identity checkpoint from the collaborator, not owner authorization or actual human labels. Six canonical Wikisource page revisions corroborated; direct oldid retrieval not verified; fiction exact printed editions and applicable rights remain unresolved. Use the source plan's new owner checklist, then freeze contiguous passages without seeing predictions, record rights and extraction provenance privately, and obtain two actual independent reviewers. Do not submit corpus, identities or labels to GitHub/Actions. No fabricated evidence.
- Execution constraint: current approved compute for automated tests is GitHub-hosted; private review CLI explicitly rejects GitHub Actions. Owner must arrange an approved private environment for actual data/model evaluation, or separately review a new privacy-preserving execution design before any change to this boundary. Do not circumvent the current CI guard. No real-book score available. Unchanged 80% per-work resolved/precision/recall floors, macro conservative F1 no regression, >=12 agreed important spans, original compression gate and owner verification mandatory.
- Stop generic tooling expansion and repeated CI while waiting for source/reader/evaluation evidence. No merge of #17/#18 or M06b; M01–M04 complete, M05a/M06a/M06a+ accepted, M07–M09 blockers and M10 deferred. Master 1544c31 unchanged. Documentation-only checkpoint on planning branch; both tested candidate heads preserved. No production approval.

## M05b handoff accepted technically; source identity verified, owner review pending — 2026-12-10

- Canonical PR #17 d113f05 against master 1544c31: 14/14 workflows passed. CI 48485246416 Python 3.12 job 148942389207: 910 passed, one skipped, three warnings. Review protocol 48485246293: 50 passed. Semantic 48485246341: 45 passed, lexical and semantic sections 24/24, overview 12/12. Original known hybrid RRF and aggregate compression report remain false; no quality waiver.
- Alternative PR #18 e202130: 14/14 workflows passed; CI 913 passed/1 skipped/3 warnings, protocol 53 passed, semantic 45 passed; same hierarchy results and aggregate compression false. Its reviewer-template helper and extra tests remain available on its original branch. Canonical #17 uniquely includes source-bound suite export and predeclared common-rubric handoff. Do not merge both or launch redundant CI. Preserve both exact heads; no production promotion.
- Public-source verification: all six proposed chapter revisions were corroborated by the permanent-link footers on the accessible canonical Wikisource chapter pages (100834, 100842, 9161, 9162, 13610, 13611). Direct oldid-only URLs could not be opened by retrieval tool, but canonical pages and revision identities were inspected. Rights notices and edition evidence documented in source plan; rights, transcription fidelity and exact extraction bounds still require owner verification. No source text or labels copied into repository; no inference on proposed corpus.
- Next action is owner-approved source freeze and two independent blind readers under the existing rubric, not another generic tooling iteration or rerun. Original independent quality and compression acceptance gates remain. Issue #15 remains unresolved, default transport unchanged. Master stays 1544c31; M01–M04 and M05a/M06a/M06a+ verified. M06b source-bound graph and M07–M10 retain dependencies and quality blockers. No release.
- This documentation-only checkpoint is separate from the tested PR #17 head to preserve exact CI evidence; no new workflow required solely for audit documentation.


## M05b canonical private review handoff — 2026-12-10

- PR #17 exact head 76f60e2 against 1544c31: all 14 workflows passed, CI 904 passed/1 skipped/3 warnings; review protocol 44 passed, including CI isolation and optional partition CLI. Semantic hierarchy 24/24 sections and 12/12 overview; original RRF and aggregate compression false. Issue #9 has no comments and no independent human evidence. No merge.
- Parallel PR #18 81fc2ca: 11/14 workflows passed; foundation, review protocol and CI failed. Protocol job 148916886393 shows test_template_rejects_invalid_reviewer with literal escaped NUL fixture did not raise; this is not evidence of real NUL acceptance. Canonical #17 retained, #18 not to be merged. Preserve alternative history and reuse only its useful model-free preflight implementation, not failed fixture.
- Add validate CLI and preflight before model loading, plus explicit export-compression-review from complete frozen suite submissions for a predeclared common salience rubric. Both complete review files validated; source bundle must be identical; original labels copied unchanged and compression digest bound, no generated labels or source text export. Operator verifies prior declaration, consent, rights and reviewer independence; no claim of independent additional holdout. Private CLI remains CI-blocked. Tests synthetic only, fresh exact-head gate required.
- Original compression gate and thresholds unchanged. No semantic promotion, no M06b reviewed graph integration, no production approval. Master 1544c31 unchanged. Issue #15 open. Next concrete owner dependency: approved source and two independent blind readers; do not continue creating duplicate review tooling after this acceptance path is verified.


## M05b private compression acceptance path; Qdrant master verified — 2026-12-10

- Master 1544c31 post-merge CI 48471375578 and Security 48471375552 both completed successfully. Diagnostic only; Issue #15 remains open, no change to default transport.
- PR #17 historical exact head 3d33d25 passed all 14 workflows, CI 901 passed/1 skipped/3 warnings, semantic 45 passed, section 24/24 and overview 12/12. Partition authored known 11/12 vs lexical 9/12; fresh 12/12 vs 12/12. Original hybrid RRF gate and aggregate compression still false; no independent source or human evidence. Issue #9 has no comments.
- Discovered private compression CLI did not expose include_partition and lacked an explicit GitHub Actions guard. Add opt-in --include-partition, digest-bound blank reviewer template, CI fail-closed guard before file access, synthetic CLI tests and protocol workflow coverage. Keep original methods, model locks, caps, thresholds and default unchanged. No real labels or sources generated. Independent two-reader evidence, rights and original compression gate remain mandatory. 
- Reconcile PR #17 with accepted master preserving prior head as parent and the new master as additional parent; preserve all three diagnostic-only master blobs and audit history. Fresh exact-head workflows required for actual code changes. Keep draft, no merge on historical results. No reviewed graph integration or production approval; M07–M09 blockers and M10 deferred.

## Qdrant diagnostic merged; partition compression quality checkpoint — 2026-12-10

- PR #16 exact head 0f95e9c on d80fea5: 4/4 workflows, 11/11 jobs, no skipped steps. Diagnostic 48467968387: both default job 148884724168 and no_keepalive job 148884724456 passed original 100k optimization gates. Each mode 400 reads/15 upserts/5 deletes, failures empty. Default vs no_keepalive optimized read p95 2073.160 vs 2184.815 ms, write-and-verify p95 2085.840 vs 2635.628 ms, wall 56.945 vs 61.127 s, refresh ratio 0.394203 vs 0.404387. Both pass, no reproduced timeout, no evidence of root cause. Independent runners and sampler overhead limit comparison. Artifacts 16364517742 and 16364882108 present; resource TSV contents not independently inspected. Retain default transport; Issue #15 remains open.
- Squash merged diagnostic-only PR #16 as 1544c31, master verified, all five changed blobs identical to accepted candidate. Post-merge CI 48471375578 and Security 48471375552 in progress at inspection. No runtime or default changes. Require both to pass before further integration.
- Parallel PR #17 head 3d33d25 against former master d80fea5: 14/14 workflows successful; CI 48468073943: 901 passed, one skipped, three warnings. Semantic 48468074024: 45 tests; lexical/semantic 24/24, overview 12/12. Opt-in partition variant known 11/12 vs lexical 9/12, fresh authored 12/12 vs 12/12. Original known hybrid RRF gate remains false, overall compression report false. Results on disclosed authored fixtures are not independent holdout approval. No default promotion, no threshold changes, no claim of real-book quality. Issue #9 still has no comments. PR #17 is now nonmergeable after #16, preserve its history; reconcile on accepted master when necessary without losing diagnostic files. Original #8/#11 remain unmerged.
- Next priority is genuine independent book review and compression acceptance, not additional unrelated structural layers. M06b source-bound graph depends on accepted M05b; M07–M09 quality blockers, M10 deferred. Four full groups plus M05a/M06a/M06a+ verified. Production release blocked. This documentation-only checkpoint on planning/qdrant-diagnostic-postmerge preserves exact master CI head.


## M06a+ post-merge accepted; M05b partition-aware candidate — 2026-12-10

- Master d80fea5da574b5807495d8c6dab954eb38c38a18 verified identical to merge commit; post-merge CI 48464191783 and Security 48464191742 both completed successfully. PR #13 accepted structural-only. Track intermittent 100k timeout in Issue #15; no root-cause or production stability claim.
- Reconcile PR #11 exact ddc7162 onto accepted master using explicit 79-path overlay. Preserve master-only M06a/M06a+ files and original #8/#11 branches. Carry forward audit records. No changes to retrieval, transaction or security policies.
- Add opt-in semantic_partition: deduplicate safe sentences in source order, use same equal-count partitions as lexical reviewed baseline, choose highest shared semantic score within each partition, source-order tie break, same cap and quarantine validation. No new model calls, no fallback, default rank candidates and private review unchanged.
- Authored compression diagnostic adds this candidate at same 48 scored pairs, same cap and existing fixtures, records missed important IDs and partition coverage. Existing semantic_global/hybrid_rrf verdict preserved separately; partition result explicitly diagnostic only. Add tests for one scorer call, old output parity, duplicate and tie handling, quarantine and private review denominator. No threshold changes, no fixture tuning or independent holdout claim. Authored diagnostic can fail; preserve results.
- Private reviewed comparison offers optional fourth candidate using the existing frozen two-reader labels and safe source budget; no human labels generated and no source corpus committed. Issue #9 still open without comments; source rights and real independent reviewers plus original compression gate required for M05b acceptance. Candidate remains draft; require fresh exact-head checks before any merge. M06b depends on accepted reviewed book intelligence; M07–M09 blocked and M10 deferred. Four complete original groups plus M05a/M06a/M06a+ accepted. No production approval.

## M06a+ merged; return to book quality — 2026-12-10

- Canonical PR #13 exact head a3d689e9844626a352920af86daced54a373cb9d now reports 14/14 successful workflows. Independent graph scope: 49 tests, 54/54 synthetic parity, CI 653 passed/1 skipped (previous audit). Security rerun passed; no waiver.
- Re-read transaction run 48358859192 and job 148841371364: all latest 10k/50k/100k jobs successful. The 100k log reports both guarded and optimized passed, refresh ratio 0.45299462278355773 (54.70% reduction, threshold <=0.9), read p95 4560.278753399961 to 3149.37954855004 ms (30.94% reduction); exact BM25 parity, profiler and three transactional reader/writer regressions passed. Original 148499516337 failure and artifact 16311343660 retained; no causal diagnosis, no new timeout/retry/default changes.
- Concurrent integration already squash-merged PR #13 as d80fea5da574b5807495d8c6dab954eb38c38a18; verified GitHub merged=true and merge commit metadata. No duplicate merge. Master push CI 48464191783 and Security 48464191742 in progress when inspected. Do not stage or merge another code candidate until both pass.
- M05b PR #11 remains draft, head ddc7162e66b22921c687d7fb714b1b6a6dcb70, nonmergeable; original #8 preserved. Issue #9 open, zero comments at inspection. Require real source rights/edition and two independent human reviewers; no generated labels or promotion.
- Compression code audit: scripts/book_semantic_compression.py uses 48 shared scored pairs over known and later-authored fixtures; src/books/semantic_selection.py uses global salience and equal rank RRF (k=60); lexical comparator uses analyze_book partition outline. Known results global 10/12, lexical 9/12, RRF 8/12; later-authored 12/12 for both semantic modes. Comparison still failed. These results do not establish that fusion weights alone caused the regression; partition coverage versus global ranking is a plausible confounder.
- Next quality experiment after master gates: pre-register independent, rights-cleared unseen evaluation with fixed labels and unchanged floors before predictions; compare lexical partition, global semantic, original RRF, and a separately named partition-aware semantic candidate at identical unique-sentence cap, same safe-source windows and shared scored pairs. Record per-window coverage, selected/missed IDs, important recall and resolved precision, quarantine/budget failures, per-work floors and runtime. Preserve existing known regression and do not tune weights against disclosed labels or count later-authored fixtures as independent human acceptance. Use source-bound review protocol and private local labels; no promotion from authored diagnostics.
- After both master gates pass, reconcile M05b on current master without discarding accepted graph query blobs or altering original #8/#11 histories; inspect explicit path/digest differences and retain all original tests. Do not bypass M05b to merge reviewed graph construction (M06b). M01–M04 complete (4/10 original groups); M05a and M06a accepted, M06a+ merged with master checks pending. M05b, M06b, M07–M09 blocked; M10 deferred. No production approval.
- Documentation-only audit checkpoint on existing audit branch while master checks execute; incorporate into canonical governance docs at the next eligible integration. No duplicate CI/PR or code changes.

## M06 query regression evidence and next decision — 2026-12-10

- Independently read original failed 100k job 148499516337: optimized mode, cycle_index 0, mixed_workload phase, eight reader errors (indices 0 through 7), elapsed 5468.81 to 5748.52 ms, Qdrant ResponseHandlingException caused by ReadTimeout. Read lock wait p95 1591.39 ms and hold p95 5666.60 ms; write wait p95 5022.41 ms and hold p95 1453.61 ms. These are observed timings, not proof of root cause.
- Current retry job 148841371364 was running isolated benchmark at last job inspection. No duplicate rerun. The first failed artifact is retained as transaction-optimization-100000-80, artifact 16311343660. Original failure remains part of acceptance evidence.
- Exact-head 10k and 50k logs passed: refresh ratios 0.25554 and 0.38900; read p95 in ms 514.69 to 240.25, and 1610.83 to 1011.91 respectively. Do not aggregate with incomplete 100k result.
- Closed alternative PR #14 completed 14/14 workflows; its 100k job 148500368711 passed, refresh ratio 0.40855, read p95 3525.17 to 2217.97 ms. Different head/runner, not evidence that PR #13 passed or that one query API is superior. Keep #14 closed, no merge or rerun.
- PR #13 diff has seven paths, none touching retrieval, transaction benchmark, transport, storage schema or runtime configuration. The original timeout resembles historical M03 intermittent failures. No proven causal relationship to new structural query API.
- Preserve original exact-head gate. If retry succeeds, inspect full original A/B thresholds and rollback/reader evidence and explicitly record intermittent recurrence risk before any merge decision. If retry fails again, stop blind reruns; isolate matched 100k control/candidate jobs with the same pinned service and unchanged workload. Record bounded server/container CPU, memory, optimizer/collection status and transport error phase without source text, keys, new retries or timeout relaxation. Evaluate transport changes separately; no default change.
- Next functional priority after query acceptance: review the source-bound graph dependency closure and the outstanding M05b quality evidence rather than continually adding unrelated structural layers. Independent review Issue #9 and compression failure remain blockers. No production approval.
- Documentation-only audit update; keep tested PR #13 commit unchanged. No new CI triggered by opening another candidate PR.


## M06 structural graph query accepted in isolation; transaction regression retry — 2026-12-10

- Canonical PR #13 head a3d689e against master 3cda8cc: 14 completed workflows, 13 passed and one failed. CI 48358859188 Python 3.12: 653 passed, one skipped, three warnings. Structural acceptance 48358859205: 49 passed (20 existing storage + 29 new query tests), 54/54 synthetic A/B query results identical (zero mismatches).
- Structural benchmark per 18 queries: 100 nodes SQLite including validation 0.03771079 s, RAM reference excluding validation 0.00074427 s; 1000 nodes 0.33790678 s vs 0.00543779 s; 4096 nodes 1.29288576 s vs 0.02372332 s. Not an equal-cost speed comparison; full projection validation retained. No semantic approval.
- Security 48358859194 succeeded after previous Ubuntu mirror failure. All other triggered workflows except transaction optimization succeeded.
- Transaction A/B 48358859192: 10k/80 and 50k/80 jobs passed; 100k/80 job 148499516337 failed during isolated mixed benchmark (5 cycles, 8 workers, 80 readers/cycle). Guarded mode passed; optimized mode failed with multiple Qdrant REST query_points ResponseHandlingException / httpx ReadTimeout, including settle_cycle reader errors. Guarded read p95 4245.574 ms and write+verify p95 5714.893 ms. No complete optimized comparison; do not infer integrity loss or declare a speed win. Runtime retrieval and benchmark source paths are unchanged by PR #13 (only graph query, tests, graph workflow, benchmark and docs changed). The timeout's underlying cause remains unverified; prior M03 transport incidents remain relevant.
- Requested one rerun of failed 100k/80 job on unchanged exact head; GitHub accepted. Do not change timeouts, workers, quality thresholds, transport defaults or ignore failed cycles. If repeated timeout, isolate same workload on accepted master and compare with candidate under identical pinned Qdrant/runner settings; inspect server CPU/memory, index/optimizer state, transport timing and cycle error ledger. Record failures, do not cherry-pick retries.
- No merge until all applicable exact-head regressions complete successfully and repeat-failure investigation is resolved where required. Master 3cda8cc unchanged; M06a verified, structural query remains candidate. PR #14 alternative closed unmerged per prior audit, do not duplicate. M05b Issue #9 still has no comments, compression and source-bound graph gates remain mandatory. Four full original modules accepted plus M05a/M06a.
- Record this checkpoint on existing integration/m06a-query-audit only, not PR #13; preserve the tested commit and avoid triggering unrelated CI.


## M06a+ query candidate reconciliation — 2026-12-09

- M06a master post-merge CI and security passed on 3cda8cc.
- Canonical query candidate is PR #13 at a3d689e; use its short-lived per-query transaction, full same-transaction snapshot validation, bounded BFS, original edge order and omission accounting. Structural workflow 48358859205 passed; its 54 synthetic benchmark queries are not semantic quality or speed approval.
- A parallel session-based alternative was staged in PR #14 at d612801, eight paths, 180 planned synthetic comparisons. Closed unmerged as superseded by #13; preserve branch and commit. Do not combine or merge both APIs. Existing #14 runs may still execute; connector has no cancel action.
- PR #13 security first attempt 48358859194 failed Docker build on Ubuntu mirror index size mismatch; static, prompt and secrets jobs passed. Requested failed-job rerun successfully, without changing Dockerfile or security policy.
- Require fresh exact-head CI, structural acceptance, security rerun and all applicable regressions before squash. Do not merge on historical checks or while active jobs remain.
- M05b Issue #9 remains open without owner evidence; compression and reviewed graph gates remain mandatory. No semantic inference or production approval.
- This audit document checkpoint is on a separate branch to avoid invalidating in-flight PR #13 checks. Incorporate record into next acceptance documentation.


## M06 structural query candidate — post-merge base verified (2026-12-10)

- M06a master 3cda8cc post-merge CI 48353698743 and Security 48353698819 both completed successfully; independently accepted storage only.
- Add opt-in query_projection using the accepted SQLite storage schema. Verify caller-supplied expected projection and every normalized row in the same read transaction as exact-phrase lookup and indexed undirected breadth-first traversal. Depth 0–3, result cap 1–128, filter every visited node by work/edition, lexical ID order per layer, induced edges in original ordinal order, exact reachable and omitted counts. No inferred relations, no runtime wiring or migration.
- Preserve full validation, including materialization of expected/normalized projection; no claim of memory or latency improvement. Benchmark against independent in-memory traversal on authored fixtures at 100/1000/4096 nodes, 18 queries each, zero-mismatch gate; report timings with asymmetric validation cost explicitly named. Retain original storage tests; new parity, filter, cycle, literal phrase, bounds, corruption, replacement, slot isolation and read-transaction tests.
- Candidate remains draft pending fresh CI, dedicated structural workflow, security and applicable regressions. Original reviewed graph builder/index/disk/scale/crash acceptance remains mandatory; no M05b human or compression gate waiver. Issue #9 has no comments at inspection. Full original groups 4/10, plus M05a and M06a accepted. M07–M09 blockers and M10 deferred.


## M06a accepted and merged; structural query boundary — 2026-12-09

- PR #12 candidate d810cbb against 9680e76 passed all fourteen workflows and 29 jobs; no skipped workflow steps. Standard CI 48350138832: 624 passed, one skipped, three warnings on Python 3.12. Structural run 48350139102: 20 passed in 0.90 seconds; exact synthetic scale parity at 100, 1000 and 4096 nodes; rollback, abrupt process exit, corruption rejection and private path tests passed. Recovery 48350139068: 26 passed.
- Security run 48350138719: remaining history/current Gitleaks findings zero; pip-audit zero and no unaudited packages; Trivy image/rootfs zero under configured policy; restart persistence passed. Other triggered regressions passed.
- Concurrent integration merged PR #12 as 3cda8cc. Verified master identical to merge and all six changed blobs identical to accepted candidate. Six integration commits and 197 distinct changed paths versus original baseline; original archive unchanged.
- Master push CI 48353698743 and Security 48353698819 in progress at inspection. Require both to pass before staging further implementation.
- Reconciled M05b PR #11 at ddc7162 passed 14 workflows and 848 CI tests. Semantic run 48349627253: 42 tests, lexical and semantic section hits 24/24, overview 12/12; separate compression comparison still passed=false. Issue #9 remains open with no owner review evidence. No M05b merge or promotion.
- PR #11 now reports not mergeable after M06a integration. Preserve its branch and original PR #8 history. Do not force-push, close or overwrite M06a. Reconcile shared docs and dependency paths only when necessary for independent quality acceptance, rather than trigger another full CI cycle solely because owner evidence is absent.
- Next structural increment: bounded exact-phrase graph navigation over M06a projection. Reuse existing schema and exact expected projection contract; do not read or trust a stored projection as the expected input. Validate snapshot and normalized rows inside the same read transaction as traversal, then hold a point-in-time read view or return materialized results before closing. Preserve private-file assumptions and explicit semantic_verified=false and production_approved=false.
- Compare an independent deterministic in-memory reference and indexed SQLite traversal using identical synthetic graph and query sets: depth 0 through 3, limits 1 through 128, work/edition filters, ordered seeds and frontier, original edge order, exact omission accounting, empty hits, cycles, slot isolation, replacement and tampered-row rejection. Parameterized queries, bounded traversal, no inferred semantic edges. Add synthetic scale checks at 100/1000/4096 nodes and report actual timings without unproven speed claims. No weakening of archived reviewed graph benchmarks.
- Do not build or promote a reviewed graph, NLI, generation or cross-book semantic candidate through this structural API. Full M06b still depends on reviewed claim/synthesis/argument-map and cross-book closure. Keep archived graph builder/index/disk/crash/scale tests intact for eventual source-bound integration.
- M01–M04 complete; M05a post-merge accepted; M06a merged with post-merge checks pending; M05b/M06b remain blocked on quality/dependency; M07–M09 quality blockers retained; M10 pending. Four of ten original complete groups, plus two infrastructure subdivisions. No production approval.


## M06a structural projection candidate — 2026-12-09

- M05a master post-merge checks passed on 9680e76. M05b reconciled on 93e41af; 79 paths versus master (75 added, four shared changed). Original PR #8 unchanged; no additional quality PR triggered while owner labels are missing.
- Introduce separate GraphProjectionStorage, a narrow structural schema and SQLite snapshot plus normalized projection storage. Extract the archived storage/CAS/differential row update pattern into an independent infrastructure contract; no imports of unaccepted book graph construction.
- The caller must supply the exact expected projection on each read. This module checks structural identity, canonical digest, endpoint integrity, row limits, slot isolation and transactional consistency, not source or semantic validity. It never asserts reviewer independence, semantic quality or production approval.
- Atomic replacement uses BEGIN IMMEDIATE, compare-and-swap, private regular files, FULL synchronous, DELETE journal, bounded SQLite row size and rollback. Reject corrupt prior state and orphan rows instead of repairing them silently.
- New synthetic tests: malformed schema, missing/duplicate endpoints, corruption, CAS, rollback, abrupt child exit, restart, private file and scale at 100/1k/4096 nodes. New structural scale limits are not substitutes for archived graph benchmark gates.
- Dedicated GitHub-hosted structural workflow plus all applicable regressions required before M06a merge. No real-book graph builder, semantic retrieval, graph query API, runtime wiring or production migration. Original graph store/index/query and real review/scale/crash-recovery gates remain deferred until dependency closure.
- M05b human review and compression blockers retained. Four of ten original groups plus M05a accepted; M06a candidate only. M07–M09 blockers remain. No production approval.


## M05a master accepted; M05b reconciliation — 2026-12-09

- Master 9680e76: push CI 48342526873 and Security 48342527387 both passed. M05a post-merge accepted.
- Original full candidate PR #8 at 035e13d remains draft and unchanged. All 14 workflows passed after rerun; quality blockers unchanged. Issue #9 remains open with zero comments at inspection.
- Old base 20406aa comparison: M05a 31 paths, full candidate 106 paths. Every M05a path is present in the full candidate; 75 additional paths. No master-only path would be lost by reconstructing the full candidate tree at this exact base.
- Preserve the full candidate's code, fixtures and workflows exactly, replace only the two governance documents with the updated M05a acceptance and reconciliation record.
- New reconciliation branch is directly descended from 9680e76. Do not merge the original PR or overwrite its history. New exact-head acceptance required before any future merge; do not create redundant PR-driven CI solely while human evidence is absent.
- Compression known hybrid RRF remains 8/12 versus lexical 9/12; no promotion or threshold changes. Independent rights-cleared labels remain missing.
- M06a may isolate structural storage only, not reviewed graph construction. M05b and full M06 still require the original review and semantic gates. Four complete original groups plus M05a accepted; no production approval.


## M05a accepted and merged; remaining quality and graph dependency boundary — 2026-12-09

- Independent infrastructure candidate PR #10 at 50dd60c against 20406aa passed all 13 workflows and 28 jobs without skipped workflow steps.
- CI 48331101413: 604 passed, one skipped, three warnings. Foundation 48331101380: 71 tests, three benchmark commands passed, 192 windows and 384 verified citations; checkpoint reused six chapters and recomputed six. Identity 48331101457: 20 tests and 96 citation resolutions. Review protocol 48331101384: 11 tests.
- Security 48331101516: zero remaining history/current secret findings, zero reported pip-audit findings with no unaudited packages, zero Trivy image/rootfs findings under configured policy; restart persistence passed. All other triggered regressions passed.
- Original archive verified unchanged; no review requests or unresolved review threads returned for PR #10.
- Squash merge created 9680e76; master verified identical. Five integration commits and 193 distinct changed paths versus original baseline.
- Master push CI 48342526873 and Security 48342527387 were in progress at verification. Require both before staging another integration candidate.
- Full PR #8 at 035e13d now has all 14 workflows successful after Security 48297996788 rerun; Docker audit and restart persistence passed without changing Dockerfile or weakening policy. This does not supersede the quality gate.
- Full M05b remains draft, unmerged, and currently not mergeable after M05a integration. Preserve exact head 035e13d and its eight commits. Do not force-push, close, or merge it wholesale. Issue #9 remains open without owner evidence.
- Compression still fails known RRF against lexical (8/12 versus 9/12); do not promote. Independent real-book labels and source rights remain unverified. M05a is infrastructure acceptance only.
- M05b reconciliation: after master gates pass, compare source blobs and explicit path sets against the accepted foundation, preserve later enhancements to shared files, carry forward all unaccepted experiments and tests in a separate draft candidate, and reconcile governance docs by content. Do not blindly replace foundation files or lose historical review evidence. No rerun solely to compensate for missing human labels.
- M06 import audit: DiskGraphSession depends on PersistentGraphStore, GraphStore and build_book_graph; PersistentGraphStore depends on IndexedGraphSession, GraphStore and build_book_graph; GraphStore imports build_book_graph. Book graph construction imports argument_map, claim_review_protocol, critical_review, cross_book_review and synthesis. These are not in accepted M05a. Automatic entity extraction and semantic matching also depend on cross-book review and entity binding/relations.
- Therefore do not copy graph store modules wholesale into master. Investigate an independently validated pure persistence/schema boundary, with no claim of graph construction acceptance, or wait for reviewed upstream dependency closure. Preserve original graph, disk, scale and crash-recovery tests for their actual scope. No graph code staged in this planning checkpoint.
- M01–M04 fully accepted; M05a merged with master regression pending; M05b blocked; M06 dependency planning; M07–M09 quality blockers; M10 pending. Four of ten original complete groups merged, plus M05a. No production approval.


## M05 modular subdivision — 2026-12-09

- Full M05 remains draft in PR #8; preserve head 035e13d and all its history.
- Latest full candidate: 13 of 14 workflows passed on first attempt. CI 48297997481: 848 tests passed, one skipped, three warnings.
- Security run 48297996788: static analysis, prompt regression and both secret scans passed. Docker build failed during apt index download due to Ubuntu mirror size mismatch. No completed image audit on that attempt.
- A failed-job rerun was already in progress when requested; no duplicate rerun, Dockerfile change or security waiver.
- Hierarchy 48297996853 repeated 24/24 lexical and semantic section hits and 12/12 overview. Compression still failed: known hybrid RRF 8/12 versus lexical 9/12.
- Issue #9 remains open. No owner-approved sources, independent human labels or metrics supplied. No full M05 merge or production approval.
- Subdivide M05 under the existing modular integration policy. M05a is infrastructure only: exact previously tested foundation tree from 87f817c, excluding later experimental semantic and generation candidates. Stage on master 20406aa.
- M05a contains book formats, structure, registry, source-bound citations, deterministic extractive/window/checkpoint primitives, scorer-independent hierarchy contract and offline review protocol. These are opt-in tools; no runtime wiring or quality certification.
- M05a requires fresh exact-head foundation, identity, review protocol, CI, security and applicable regression workflows. The earlier foundation checks were 13 of 13 on 87f817c; they are historical evidence, not fresh acceptance.
- Human quality and semantic compression acceptance remain mandatory for M05b. Do not interpret M05a integration as acceptance of full M05, abstract summaries, book-quality metrics or a change to the human rubric.
- Keep original PR #8 untouched and draft while M05a is evaluated. If M05a merges, re-extract the remaining dependency closure on the new master; preserve original history and do not merge conflicting or unaccepted parts.
- M01–M04 accepted. M05a staged independently; M05b blocked. Full group count stays 4/10 until full M05 acceptance. M06 waits for dependency review; M07–M09 blockers unchanged; M10 pending.


## M05 independent review tooling verified — owner evidence pending (2026-12-09)

- Exact PR #8 head 371eef1 passed all 14 workflows and 29 jobs. Python 3.12 CI run 48293964220: 848 passed, one skipped, three warnings. Independent review protocol run 48293964089: 33 passed. Foundation: 295 tests and all four benchmark commands passed.
- Real semantic run 48293964200: 42 tests; lexical 24/24, semantic 24/24, overview 12/12 on authored fixtures; separate compression experiment still failed, no promotion. Security and all triggered regression workflows passed.
- Master remains 20406aa; no unresolved inline review threads returned, PR remains draft. Automated acceptance is not independent human review.
- Issue #9 tracks actual owner acceptance. Three Vietnamese works, six chapter pages, two genres proposed, with fixed Wikisource revisions in docs/m05-real-book-source-plan.md. Sources not imported, rights not independently confirmed, no human labels or predictions generated. Local trusted operator prepares and freezes corpus before review.
- No further code changes or repeated benchmark cycles solely because human evidence is absent. Preserve exact tested code and thresholds; next action is owner source approval and two actual independent readers, then scoring, verification and current-head merge review.
- M01–M04 verified (4/10). M05 automated checks pass but independent review blocked. Experimental compression remains rejected. M06 awaits M05; M07–M09 quality blockers, M10 pending. No production approval.


## M05 automated acceptance verified; independent review handoff (2026-12-09)

- Exact candidate 27567ee (PR #8) completed all fourteen workflows and 29 jobs successfully. Standard CI run 48275308868: 839 passed, one skipped, three warnings on Python 3.12. Foundation run 48275308949: 71 + 159 + 65 tests passed; all four archived extractive, window, checkpoint and abstractive protocol benchmark commands passed. Identity/citation: 20 tests and both benchmarks; independent review protocol: 11 tests.
- Real semantic run 48275309004: 42 tests, authored fixture of three books and twelve chapters. Lexical and semantic both 24/24 section hits, overview 12/12. All three original hierarchy checks passed. No claim of real-book human acceptance or superiority to lexical.
- Compression diagnostic remains FAILED: known global 10/12 vs lexical 9/12, known hybrid RRF 8/12; fresh authored global/RRF 12/12 each. Keep experimental and do not promote. Do not change thresholds or tune and re-certify on the same disclosed labels.
- Selection/compression dependency closure from 27567ee is preserved. No M06/M07/M08/M09/M10 transitive behavior promoted.
- Add offline blank reviewer template and strict two-file assembly to existing private real-book suite CLI; no automatic labels, predictions, private text upload or production change. Add synthetic validation tests and dedicated protocol workflow coverage. Owner handoff guide records unchanged rubric and commands.
- Independent human review remains BLOCKED until owner provides rights-cleared sources and two actual independent readers' labels. No real source or reviews were supplied; no invented human acceptance. Current new head requires fresh checks.
- PR #8 remains draft; master 20406aa unchanged, M01–M04 verified (4/10); M05 not merged. M06 waits; M07–M09 quality blockers retained; M10 pending; no production approval.


## M05 selection and compression closure — 2026-12-09

- Foundation 87f817c: all 13 workflows passed. M04 master remains accepted at 20406aa.
- Parallel increment 824c037 restores claim synthesis, multi-level summary, deep reading, argument mapping, real-book protocol and locked semantic scoring.
- On 824c037, standard CI, book foundation, identity, independent review protocol, recovery and real semantic workflow passed at inspection. Other workflows were still running.
- Preserve that increment; do not overwrite its isolated scorer or quarantine implementation.
- Restore lexical, budgeted lexical, partitioned budget selection, compression and budget review, five CLI/challenge scripts and their associated tests from the archive.
- Selection imports use the already isolated quarantine_validation helper; no Local Generator or Router dispatch.
- Restore constrained-selection tests except the local-generator holdout gate, which remains mandatory in M09. Restore numbered-source tests in a separate test file.
- Add all ten selection/compression/numbered-source test files to the existing foundation workflow, retaining earlier tests and benchmarks.
- No model revision, quality thresholds, security rule, runtime default or protected master changes.
- Require fresh exact-head regression, semantic, identity and review protocol checks. Independent human labels for real-book review remain missing; protocol tests cannot certify human review.
- Keep compression experiment verdict separate from hierarchy verdict. No promotion of unaccepted compression or local generation.
- M05 remains draft. Do not merge before complete gate review and resolution of independent review requirement.


## Latest checkpoint — M05 foundation verified; dependency isolation and deep reading candidate (2026-12-09)

- PR #8 foundation on 87f817c passed all thirteen workflows and 28 jobs. Python 3.12 CI: 604 passed, one skipped, three warnings. Foundation: 71 tests passed; identity/citation: 20; independent review protocol: 11. Long window fixture: 192 windows, 384 verified citations; checkpoint fixture reused six chapters and recomputed six; identity/citation fixture: 96 citations, semantic verification false. These are fixture/protocol results, not independent book-quality approval.
- Restore archived claim protocol, synthesis, semantic verification, deep reading, multi-level summary, critical review, argument map and real-book suite tools and tests. Restore original abstractive protocol benchmark; it is not actual local generation acceptance.
- Extract numbered request, quarantine and validation functions unchanged from Local Generator into a pure helper. Semantic selection imports this helper; no causal model dispatch.
- Isolate the archived reranker initialization, calibration, exact pair encoding and CPU FP32 scoring methods into the book scorer, retaining revision, manifest verification, model locks, pair/aggregate budgets and deadlines. No Router adapter or routing decisions are imported. Real hierarchy benchmark and original acceptance thresholds retained, with original semantic selection/compression experiment and fixture.
- Add dependency isolation tests for busy lock, token budget, pair limits and quarantined completion. No fresh runtime results yet on this candidate.
- Remaining M05 closure: lexical/budgeted/partitioned selection, compression review and corresponding tests, constrained-selection tests (the local-generation holdout test belongs to M09), all independent real-book labels. Remaining M06 graph, M07 NLI, M08 Router, M09 local generation, M10 cross-book reasoning stay deferred. Keep original archival test commands and thresholds. No production approval or merge on partial results.


## Latest checkpoint — M04 post-merge verified; M05 foundation candidate (2026-12-09)

- Master remains 20406aa; PR #7 merged. Post-merge CI run 48264972142 and Security acceptance run 48264972052 both completed successfully on that exact head.
- M01–M04 merged and post-merge verified (4/10). M05 is a draft integration candidate, not accepted.
- First staged increment restores archived book structure, formats, identity, citations, windowed summaries/checkpoints, extractive book intelligence, scorer-independent hierarchy and independent review protocol, with archived tests and benchmark fixtures.
- Existing identity and review-protocol workflows restored unchanged. New foundation-only workflow executes original extractive, window and checkpoint benchmarks plus hierarchy contract tests. This supplements, not replaces, archived long-form and real semantic acceptance.
- Remaining M05: claim/synthesis, evidence selection, multi-level summary, deep reading, critical review, argument mapping, semantic scoring and remaining applicable benchmark commands. Preserve every deferred test and original quality threshold. Keep full semantic workflow pending until its locked model dependency is isolated from unaccepted Router; no substitute synthetic score. Separate pure quarantine helpers from Local Generator before restoring dependent selection code.
- Independent human review evidence remains required; protocol tests alone do not certify real-book quality. No model dispatch, runtime default change or production approval. M06 graph, M07 NLI, M08 Router, M09 local generation and M10 reasoning remain deferred. No M05 merge until complete scope and exact-head gates pass.


## Latest consolidation checkpoint — M04 accepted, M05 dependency review

M04 PR #7 accepted on 8dbbabe against c1ad4e4. All 11 workflows and 33 jobs passed. Standard CI 48259753195: 502 passed, one skipped, one warning. Catalog run 48259753225: 33 functional tests and seven subsequent jobs passed. Catalog scale at 100k used synthetic documents and a memory sink; ingest 76.51s, 1307.05 docs/s, put p95 8.88ms, outbox 559.74 events/s, backup 0.612s and restore 0.621s. Vector batch 10k used synthetic embeddings; 23.64s, 422.93 docs/s. Real BGE-M3 lifecycle passed; guarded scale 15.83s (16.17 docs/s), evidence recall 1.0, NDCG 0.967824 on the fixture. No production-scale real-model claim. DR 48259753164: 26 passed, four collections. Security 48259753369: zero historical and current findings. Ubuntu 48259753192: zero package audit and HIGH/CRITICAL scan findings, 12 model comparisons and 26 recovery tests passed. All triggered retrieval and mixed regression workflows passed. No default promotion or production migration.

Squash merge created 20406aa on master, exact same Git tree as accepted candidate and sole parent c1ad4e4. Archive verified preserved; no unresolved review threads returned. Post-merge CI 48264972142 and security 48264972052 pending at verification. Do not stage M05 implementation until both pass.

### M05 dependency preflight — Book Intelligence and evidence review

- Scope: book structure, formats, identity, citation integrity, hierarchical extractive summary, windowing/checkpoints, evidence selection, claim review, multi-level summary, deep reading, critical review and argument mapping.
- Preserve deterministic synthesis and validation separately from real-model generation. Synthetic claim protocol tests are not local generator quality approval.
- Existing book workflow mixes graph, cross-book and generation-related tests. Split by dependency closure, retain every applicable command and move deferred checks to their owning modules; no silent deletion.
- Identity workflow has independent identity and citation tests and benchmarks. Review protocol workflow verifies the review CLI and protocol tests; this is not independent human-label acceptance.
- Hierarchical summary directly imports core book intelligence. Multi-level summary depends on claim review and synthesis; deep reading depends on multi-level summary and review protocol; critical review shares synthesis; argument map depends on critical review.
- Semantic selection imports quarantine_request and validate_quarantined_completion from local_generator; that module imports abstractive protocol, local model lock and local model assets. Isolate pure quarantine/validation helpers or explicitly retain dependency-only helpers with no model dispatch/default promotion; verify exact parity and import tests.
- BookSemanticScorer currently imports SemanticEvidenceAdapter. That adapter imports integrated_router, intelligent_router, local_sentence_adapter and pinned model assets. Do not integrate unaccepted M08 router simply to satisfy M05 imports. Inspect the scorer contract and extract a narrow locked scoring dependency if feasible, preserving model revision, manifests, offline verification, bounds and quality thresholds. Otherwise keep real semantic acceptance blocked and explicitly separate independently accepted deterministic foundation from it.
- Book semantic benchmark also imports pinned manifests, scorer/model assets, and semantic compression; retain the real gate after dependency resolution. Do not fake model scores or substitute synthetic tests.
- Cross-book semantic matching depends on reviewed relations and cross-book review. Entity resolution depends on entity attribute binding. Keep graph/entity/cross-book relationship features for M06/M10 per dependency audit.
- Local generation quality stays M09; independent NLI quality stays M07. No merge of blocked behavior by transitive import.
- Need full fixture, packaging, local import and regression audit before candidate. Preserve legacy runtime and security. No production approval.
- This is preliminary dependency review, not implementation or complete dependency closure.

| Module | Current state |
|---|---|
| M01–M03 | Merged and post-merge verified |
| M04 | Merged; post-merge checks pending |
| M05 | Dependency preflight; semantic coupling identified |
| M06 | Waiting on M05 |
| M07–M09 | Model quality blockers |
| M10 | Planned |

Earlier sections retain historical evidence. Current checkpoint supersedes old statuses.


## M04 integration acceptance — 2026-12-09

- M04 accepted on 8dbbabe, PR #7, against c1ad4e4.
- All eleven workflows and 33 jobs passed; no skipped workflow steps.
- CI run 48259753195: 502 passed, one skipped and one warning on Python 3.12.
- Knowledge Library run 48259753225: all eight jobs passed, including 33 catalog regression tests.
- Recovery run 48259753164: 26 passed. Security run 48259753369: zero remaining history and current findings.
- Catalog scale passed 10k, 50k and 100k. At 100k, 99,900 active documents and put p95 8.88 ms.
- Synthetic vector batch passed 1k, 5k and 10k. At 1k serial versus batch32 initial indexing 16.85 to 1.24 seconds.
- At 5k and 10k batch32 initial indexing 10.65 and 23.64 seconds; final counts 4,980 and 9,980. No serial comparison at those sizes.
- Real BGE-M3 lifecycle: scale time 45.57 to 15.83 seconds, ratio 0.34735; final 272 chunks for both modes, fixture recall and evidence recall 1.0, failures empty.
- M01 through M03 applicable regressions passed. Transport A/B not triggered on this exact M04 revision; its earlier accepted workflow is unchanged.
- Squash merge created 20406aa on master. Four integration commits and 164 distinct changed paths over baseline.
- Push CI 48264972142 and security 48264972052 pending at verification.
- Domain router remains deferred. No production migration, default promotion, untrusted parser sandbox or production approval.
- Archive preserved.

## M05 preparation — Hierarchical Book Intelligence

- Wait for M04 master post-merge checks before staging code.
- Prioritize deterministic book structure, identity, edition, citations, windows, checkpoint and evidence-backed multi-level summaries.
- Preliminary import audit: structure and windows depend on core book intelligence; identity depends on checkpoint; citations depend on formats and structure.
- Multi-level summary, deep reading and critical review depend on claim review and synthesis. Synthesis imports abstractive candidate schema. Inspect these coupled interfaces without promoting unaccepted generation.
- Semantic selection imports local generator quarantine functions. Review whether safe schema/validation helpers can be separated from model execution; no live local-generation or NLI promotion.
- Review protocol and independent label workflow must preserve owner/reviewer evidence requirements. Synthetic fixture results do not substitute for independent real-book review.
- Historical long-form workflow mixes book core, graph, cross-book relations and budget/selection tests. Split by dependency closure; retain each deferred gate in its intended module, not silently delete it.
- Book identity/citation and independent review workflows are candidate M05 gates. Audit hierarchical semantic model assets and fixtures before inclusion.
- Keep M06 graph persistence, M07 NLI, M08 router, M09 local generation and M10 cross-book reasoning separate unless a shared helper is independently justified.
- No reduced quality requirements or weakened evidence checks. No M05 merge without fresh CI and applicable book gates.
- M05 planning only; no implementation or production acceptance.

| Group | Current state |
|---|---|
| M01–M03 | Merged; post-merge checks passed |
| M04 | Merged; post-merge checks pending |
| M05 | Dependency audit and preparation |
| M06 | Waiting on M05 |
| M07–M09 | Model quality blockers |
| M10 | Planned |


## M04 independent candidate — 2026-12-09

- M03 post-merge CI 48247435028 and security 48247434996 passed on c1ad4e4.
- M01 through M03 remain merged and post-merge accepted.
- M04 uses the archived catalog, outbox, ingestion, RAG sink and recovery modules, their six test files and three benchmark scripts.
- Eight shared dependencies match the archived revision: document loader, library manager, AdvancedRAG, vector store, transaction journal, mixed writer profiler, real concurrency runner and operations comparison.
- Import review: catalog/outbox standalone; ingestion uses existing loader and classifier; sink uses outbox and ingestion; recovery uses catalog and ingestion.
- Keep knowledge domain router and its tests deferred because they depend on the unaccepted intelligent router.
- Preserve existing source, package manifests, runtime defaults, legacy library behavior and security workflows.
- Catalog ingestion is opt-in for trusted documents, not a security sandbox. OCR is not provided for image-only documents.
- The sink requires a journaled Qdrant hybrid index and excludes optional graph/cards/contextual derivatives. It provides eventual consistency, not automatic legacy migration.
- Restore archived catalog acceptance workflow without reducing workload or thresholds.
- Require catalog regression, catalog scale 10k/50k/100k, vector batch 1k/5k/10k, real BGE-M3 lifecycle, standard CI, security, recovery and container compatibility.
- The archived library documentation records historical evidence, not fresh candidate acceptance.
- No production migration or release. Candidate acceptance pending; no M04 merge until required gates pass.
- M03 transport recurrence risk remains recorded; no causal claim.

| Group | Current state |
|---|---|
| M01–M03 | Merged; post-merge checks passed |
| M04 | Independent candidate; acceptance pending |
| M05–M06 | Waiting on dependencies |
| M07–M09 | Model quality blockers |
| M10 | Planned |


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
- Post-merge CI 48247435028 and security 48247434996 completed successfully on master.
- Preserve archive and original draft PR.

## M04 preparation — Knowledge Library 2.0

- Post-merge master checks passed; M04 staging authorized.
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
| M03 | Merged; post-merge checks passed |
| M04 | Independent candidate; acceptance pending |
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
