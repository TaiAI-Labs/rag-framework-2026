# Master Plan — 2026-12-09

## M05b and stacked prototype synchronized after PR 23 master acceptance — 2026-12-11

- Live master 943b004 verified; both postmerge push CI 48785176971 and Security 48785176851 completed successfully. PR 23 remains merged. Previous exact-head PR 18 had 14/14 successful workflows; PR 24 had three of four workflows pass (historical scanner finding). These are prior-head results, not fresh acceptance.
- Reconciled draft PR 18 by non-force, expected-head ref update from 3884812 to 95075538b6c12593a837934f2166174c99c3815a with accepted master as second parent. Overlay only the three changed master paths (.gitleaksignore, scripts/benchmark_retrieval_load.py, tests/test_retrieval_load_gate.py); full recursive tree verification found all 414 expected blob paths, modes and hashes matched and no conflicts. Live compare: seven ahead, zero behind master, 79 changed paths.
- Reconciled stacked draft PR 24 from ef7e914 to 520eea6add6bc9ac17483eb86d0655704bf2a76b with new PR 18 as second parent. Same three-path overlay; all 416 expected blob paths, modes and hashes matched. Live compare against PR 18: two ahead, zero behind; only two synthetic prototype files differ. Both PRs technically mergeable but remain draft; no prototype integration or master merge.
- New PR 18 exact-head checks automatically triggered, 10 running and four queued at first inspection. PR 24 exact-head checks not yet listed at first inspection; verify actual triggers and exact head before acceptance. No manual duplicate dispatch. Keep original compression failure and independent book-review requirements; owner source rights, real blind reviewers and compliant compute still unresolved. No actual public-data adapter, consent or disclosure approval. No new ranking, runtime, thresholds or transport changes. M06b dependent; M07-M09 quality blocked; M10 deferred. Issues 15 and 21 stay open; no production approval.

## PR #23 exact-head acceptance and squash integration — 2026-12-11 19:44 ICT

- Accepted PR 23 head 7b5c8ea: all six workflows and all nineteen jobs successful; CI Python 3.12 683 passed, one skipped, three warnings. Historical and current Gitleaks both zero findings; all security jobs pass. No inline review threads. Three changed paths only: benchmark validator, tests and exact historical scanner locator.
- Downloaded nine exact-head benchmark ZIPs and locally matched each digest to API metadata; all nine JSON reports passed with empty failure lists. Retrieval IDs 16505086527 (10k), 16504393448 (50k), 16504648501 (100k); transport retrieval IDs 16503724432 and 16504773663. Each 1280 queries, zero invalid, guarded recall 1.0 at every level, total 6400 queries. Standard 20-worker guarded legacy to combined p95: 202.267 to 89.125 ms, 1735.773 to 443.088 ms, 3305.515 to 836.876 ms. Original unguarded comparison still false at 50k and 100k, true at 10k. Transport 10k default 358.493 to 163.183 ms, no_keepalive 266.192 to 104.461 ms. Ordinary transport 100k IDs 16505925440 and 16506415072; sustained 100k IDs 16505094735 and 16507425474; reports passed. No causal transport claim or real-model recall generalization.
- Concurrent session completed squash merge PR 23 as 943b004 at 12:44 UTC; rechecked live master and full recursive tree, all 339 blob paths and hashes identical to accepted candidate. My attempted ready transition was stopped by changed-head/base/state guard; no duplicate merge. Postmerge push CI 48785176971 and Security 48785176851 in progress at inspection. Require both before any further book integration.
- PR 18 and stacked PR 24 unchanged at 3884812 and ef7e914; reconcile in dependency order only after master push acceptance. Keep both drafts; original compression, independent source rights, real blind human reviews and compliant compute gates still unresolved. M06b waits, M07-M09 quality blocked, M10 deferred. Preserve issue 15/21 and original failure evidence; no runtime/default or thresholds changed, no production approval.

## Retrieval evidence integrity PR 23 merged — 2026-12-11 19:42 ICT

- Exact repaired head 7b5c8ea on bcbf047: six of six workflows and nineteen of nineteen jobs succeeded; only conditional non-applicable transport experiment steps skipped. Standard CI 48754081887 Python 3.12: 683 passed, one skipped, three warnings. Security run 48754081922: full history 442 commits scanned, zero findings; current tree zero findings. Static, Docker and prompt regression passed. Narrow exact historical artifact-checksum fingerprint only; no scanner-rule change. No unresolved review threads; ahead two, behind zero before merge.
- Downloaded nine fresh benchmark ZIPs on exact repaired head and computed local SHA-256 matching API metadata. Artifact IDs: 16505086527, 16504393448, 16504648501 (retrieval 10k/50k/100k); 16503724432, 16504773663 (transport retrieval default/no_keepalive); 16505925440, 16506415072 (ordinary mixed); 16505094735, 16507425474 (sustained mixed). All nine JSON reports passed=true with empty failure lists. Original unguarded comparison remains false at 50k/100k, true for 10k; preserve guarded acceptance and thresholds. No ranking or runtime changes; no causal transport superiority or root cause claim. Keep issues 15/21 open.
- Marked PR 23 ready after exact-head acceptance and squash merged with expected head check; result master 943b004e4af8c8bdbcfc8d480e8917ddfb427070. Verified live master, merged state and all three changed blob identities (.gitleaksignore, scripts/benchmark_retrieval_load.py, tests/test_retrieval_load_gate.py) against accepted candidate. Postmerge workflows: Security acceptance 48785176851 in_progress; CI 48785176971 in_progress. Require postmerge CI and security success before reconciling book candidates.
- Preferred draft PR 18 still 3884812 (previous 936 tests), stacked draft PR 24 still ef7e914 (previous 968 tests, history scan failure now addressed on master but not yet inherited). Preserve both; synchronize only after master postmerge checks pass, verify tree overlay and exact-head regressions. No duplicate manual dispatch or M05b merge; original compression failure, independent blind readers, exact source rights and approved compliant evaluation remain unresolved. No real public adapter or disclosure approval. M06b dependent; M07-M09 quality blocked; M10 deferred. No production approval.

## PR #23 and #24 technical acceptance and historical checksum finding — 2026-12-11 16:25 ICT

- Initial exact head PR 23 (4a6cd5c): six workflows completed, five pass and one fail; 18 of 19 jobs pass. CI run 48749826855 Python 3.12: 683 passed, one skipped, three warnings (+17). Retrieval 10k/50k/100k and all six transport matrix jobs pass; only conditional non-applicable experiment steps are skipped. PR 24 (ef7e914): four workflows completed, three pass and one fail; nine of ten jobs pass. CI run 48749850857 Python 3.12: 968 passed, one skipped, three warnings (+32). Synthetic prototype tests accepted functionally for this head, not public adapter or real semantic quality. Both security runs fail only full-history Gitleaks.
- Downloaded two locator-only ZIPs (16501663683 and 16503275930); locally calculated digests match Actions metadata and both inventories contain the identical single history locator and zero current-tree findings. Read exact historical documentation line 7 at commit 5f53b73. The flagged string is a publicly reported SHA-256 checksum for semantic artifact 16490549851, matching its API digest on head 3884812. No credential at this location. This is a narrowly verified false positive, not blanket clearance or a rotation requirement.
- Concurrent repair on PR 23 advances head to 7b5c8ea, with only three lines added to .gitleaksignore: one exact historical commit/path/rule/line fingerprint and explanatory comment. Verified exact diff; no scanner rules, current-tree waiver, history rewrite, runtime or threshold changes. Preserve the repair rather than duplicate it. Fresh workflows: Security acceptance 48754081922 in_progress; Qdrant transport A B diagnostics 48754081921 in_progress; CI 48754081887 in_progress; Container base candidate acceptance 48754081895 in_progress; Disaster recovery drill 48754081912 in_progress; Retrieval load benchmark 48754081923 in_progress. Do not merge until exact-head required checks and security are green. PR 24 remains unchanged pending security repair inheritance after master acceptance.
- Independently downloaded nine benchmark ZIPs on original PR 23 head. Local SHA-256 matched all nine API digests; parsed each JSON, all report passed=true, empty failure ledgers. Retrieval artifacts 16501504254/16503420167/16503720411 at 10k/50k/100k, plus transport retrieval 16503211253/16502767364. Each 1280 measured queries, zero invalid results, guarded recall 1.0 at all worker levels, 6400 measured queries total across five reports. Standard 20-worker guarded legacy-to-combined p95: 10k 352.39 to 124.00 ms, 50k 1469.27 to 362.28 ms, 100k 3242.25 to 901.77 ms. Original unguarded comparison passes 10k and remains false 50k/100k; retain guard and original thresholds. Transport 10k default 224.08 to 102.71 ms and no_keepalive 383.98 to 155.70 ms. Ordinary 100k artifacts 16503481081/16502992863 (80 reads per mode); sustained 100k artifacts 16504086064/16504310079 (400 reads per mode); all legacy/guarded rows pass. Separate hosted runners, no causal transport claim. Retain issues 15 and 21.
- Next: finish PR 23 exact-head repair checks, squash only if all pass, verify post-merge master before reconciling preferred PR 18 and stacked PR 24. Keep all evidence and branches. PR 18 independent corpus rights, two actual blind reviewers, compliant compute and failed compression gate remain blocking; no live public adapter or disclosure approval. No merge in this checkpoint, no duplicated dispatch, no production acceptance.

## PR 23 and PR 24 historical scanner finding — 2026-12-11 16:25 ICT

- Live master bcbf047 unchanged. PR 23 initial candidate 4a6cd5c: five of six workflows passed; CI 683 passed, one skipped, three warnings. All three retrieval sizes and six transport diagnostic jobs passed. Recovery and container passed. PR 24 initial synthetic candidate ef7e914: three of four workflows passed, CI 968 passed, one skipped, three warnings. Both security runs failed the history scan only; current tree zero, static analysis, prompt regression and Docker security passed.
- Independently downloaded three exact-head retrieval ZIPs from PR 23, checked SHA-256 against GitHub metadata and read JSON. Artifact IDs 16501504254, 16503420167, 16503720411: each 1280 measured queries, zero invalid, empty failures, guarded recall 1.0 at every worker level. At 20 workers legacy to combined guarded P95 ms: 10k 352.389 to 124.000, 50k 1469.272 to 362.279, 100k 3242.249 to 901.768. Original comparison passes only at 10k; 50k and 100k failures retained. No real-model generalization or transport cause established.
- Both failed secret jobs report the identical historical locator in the planning branch, commit 5f53b73, docs/master-plan-2026.md line 7, generic-api-key. Fetched exact historical line and matched its 64-hex artifact SHA-256 to the semantic artifact 16490549851 GitHub metadata, not a credential. Current tree scan reports zero. Added only one historical locator to existing .gitleaksignore on PR 23 in commit 7b5c8ea; direct compare confirms only three added lines in that file. No rule, path wildcard, current-tree exclusion, scanner configuration or runtime changes. Preserve historical record; no history rewrite.
- Fresh PR 23 exact-head workflows triggered: six in progress at inspection. Require all to pass, including historical and current secret scans; then squash independently and verify master push checks. Do not merge PR 24 to master; its synthetic design remains stacked on PR 18, pending reconciliation and separate review after the security repair is accepted. No duplicate rerun of unchanged PR 18. Issue 9 rights, two independent reviewers, compliant compute and original compression gate remain blocking. Issues 15 and 21 remain open; M06b and M07-M09 blocked, M10 deferred. No production approval.

## M05b synthetic hosted integrity prototype — 2026-12-11

- Rechecked unchanged master bcbf047 and PR #18 3884812: master 2/2 push workflows and candidate 14/14 PR workflows completed successfully, no active run on those exact heads. Prior 936 tests and four verified ZIP reports remain historical exact-head evidence; original compression and independent holdout still false. No repeat dispatch.
- Advance design 6d04b17 only at synthetic prototype level, separate from tested preferred candidate. Created draft stacked PR #24 (base integration/m05b-private-review-handoff at 3884812, head experiment/m05b-hosted-synthetic-preflight at ef7e914fcc07a06dd800950c8ab0c83f72b545e9). Direct compare: one new commit, two added paths only: scripts/m05_hosted_synthetic_contract.py and tests/test_m05_hosted_synthetic_contract.py. No private CLI, ranking, scoring, quality threshold or workflow definition changes.
- Prototype verifies a caller-trusted SHA-256 manifest, exact synthetic scope, candidate/model hex refs, four fixed in-memory blob names, per-blob hashes, duplicate JSON keys, bounds, malformed input, and duplicate synthetic slot bytes. Fixed error and allowlisted metadata outputs; separate hierarchy/compression/partition flags; synthetic decision always HOLD, production_approved=false and no independent holdout claim. 32 parameterized test cases authored (not yet certified). No file/network IO, CLI, model loading, real corpus or labels. Synthetic digest trust and slot uniqueness are not approval, consent or human independence; no real package schema/adapter, real evaluation or security certification.
- Initial exact-head workflows on PR #24: CI 48749850857 queued; Security 48749850967 queued; Recovery 48749851077 queued; Container 48749850891 in progress. Existing workflows only, no extra model or manual run requested. Require exact-head checks and actual test log before considering integration into the draft, not master.
- Concurrent planning update ad871b7 preserved in full, including separate PR #23 retrieval evidence integrity work. Reconcile #23 independently if accepted before any book integration. Owner authorization for public-data disclosure, exact editions/rights, two actual independent reviewers and consent still absent. Do not implement a live hosted public route, bypass private CLI guard, upload private inputs or merge any M05b code without closing original and independent quality gates. M06b waits, M07-M09 quality blocked, M10 deferred. Keep #15/#21 open. No production approval.

## Retrieval evidence integrity candidate and exact-head artifact audit — 2026-12-11

- Live master bcbf047 and preferred draft PR 18 at 3884812 unchanged; all fourteen candidate workflows pass. Issue 9 still lacks approved exact source rights, actual blind human submissions and compliant private compute; original compression gate remains false. Do not merge the book candidate or bypass privacy controls.
- Independently re-read seven locally downloaded ZIPs and recomputed SHA-256 matching the GitHub metadata obtained for the same head. Retrieval artifacts 16491241161, 16489854821, 16491645474; transaction artifacts 16490059262, 16490699319, 16491476302; semantic artifact 16490549851. All three guarded retrieval reports pass with zero invalid results, guarded recall 1.0 on every worker level and route; original comparison passes only at 10k. Combined unguarded recall 77/80, 39/80, 40/80 at 10k/50k/100k, respectively; filtered lexical leader and strong lexical target coverage 80/80 each, dense candidate coverage 67/80, 21/80, 13/80. Legacy unguarded recall 77/80, 41/80, 47/80. Counts repeat across four worker levels, not independent cases. Broad route combined recall 19/20, 4/20, 5/20. Synthetic hash 64d embeddings; this is not a real-model generalization or proof of causal ranking failure. Preserve guard, original comparison failures and thresholds. Semantic original compression still false, no independent holdout; no transport root cause established.
- Concrete integrity gap: evaluate_reports previously accepted unvalidated unguarded recall values (including NaN, where comparisons can return false) and did not require worker report identity or consistent aggregate/route hit counts. Separate draft PR 23 at 4a6cd5c25d13ec40331b20187f4319ea5c6d94f1 on master changes only scripts/benchmark_retrieval_load.py and tests/test_retrieval_load_gate.py. Validate exact modes, corpus identity, integer query counts, finite bounded recall representing integer hits, consistent overall/route totals and bounded integer invalid count. Add seventeen parameterized cases, preserve existing valid failure tests and threshold boundary parity. No extra timed queries, ranking, runtime, thresholds or transport changes. This is evidence-integrity hardening, not recall repair. Require fresh CI and applicable benchmark checks; no merge yet.
- M01-M04 accepted, M05a and M06a/M06a+ accepted; M05b and M06b remain blocked, M07-M09 quality blocked, M10 deferred. Issues 15 and 21 stay open. If independent PR 23 passes, squash separately and verify master before reconciling M05b. No duplicate unchanged PR 18 workflows or production approval.

## M05b artifact verification and hosted-only evaluation design — 2026-12-11 15:12 ICT

- Live master bcbf047 and preferred draft #18 exact head 3884812 unchanged; both master push workflows and all fourteen candidate pull-request workflows completed successfully, zero queued/running on those heads. No new CI or inference dispatched. Prior verified 936 standard tests, 63 review protocol and 45 semantic tests stand.
- Downloaded four exact-head ZIPs, computed local SHA-256 and matched all four GitHub metadata digests; parsed the JSON contents. Semantic artifact 16490549851 (20dcd667e520bb75e89b0ea89c0a2195f7a0fe668d9e9da54d152660c8cdc4a1): complete hierarchy passed, lexical and semantic 24/24, overview 12/12, pinned BGE reranker revision 4fbe71308d6800b0dc717b8c148c8d399deb909d, six asset hashes reported. Shared compression 48 pairs, 1192 input tokens, 6022.49 ms; original compression false, partition diagnostic true, independent holdout false, production approved false. No independent quality evidence.
- Retrieval 10k artifact 16491241161 (b3c7ee7d11b8016e2bc58d2123ea364ee0dfffcdde1fc3012f092d80020a8972): 1280 measured queries, zero invalid, zero failures, guarded recall 1.0 at every level, legacy to combined guarded 20-worker p95 254.971 to 117.461 ms. Transaction 100k artifact 16491476302 (79098b93cfbd68f7ed97a5cc1c00d271711c39f2b9f8cc29c196cab8029e9a6b): both modes pass, 400 reads/15 upserts/5 deletes each; read p95 3410.995 to 2164.614 ms, write/verify 3673.498 to 2281.873 ms, refresh ratio .393309. Sustained mixed 10k/20 artifact 16490629351 (2452dff64ee7694f2125a963649de1c5b57bbcbbe2591e45853786edb8e57839): 100 reads/15 upserts/5 deletes each; legacy to guarded read p95 1787.922 to 476.485 ms, both pass. All three default transport, empty failures. These are selected regression artifacts, not proof of permanent transport fix, root cause, or all artifacts verified. Keep #15/#21 open.
- Hosted-only compute constraint addressed at design level: docs/m05-hosted-public-evaluation-design.md, commit 6d04b1726c1afec24d5366edd5ec9a74fb0deff6. Proposes separately reviewed public-only entrypoint, strict approved manifest, source/label disclosure consent, blind frozen chronology, exact ref and digest binding, least-privilege manual hosted workflow, pinned assets, aggregate-only reports, synthetic parity and threat tests. Existing private CLI guard stays unchanged. This is not authorization to upload private data, a working hosted evaluator or an accepted source set. No source/labels collected; no model or runtime code changed.
- Next owner decision: whether to permit a separately reviewed public-data evaluation route (only with verified source rights and explicit reviewer publication consent), or retain private compute route. After approval, implement isolated synthetic adapter and security tests; actual two blind human reviews, frozen source and original plus independent quality gates remain mandatory. Keep #18 draft, M06b dependency hold, M07-M09 quality blocked, M10 deferred. No merge or production approval.

## M05b exact-head technical acceptance and quality hold — 2026-12-11 13:00 ICT

- Rechecked live master bcbf047 and preferred draft PR #18 at 3884812a096522ac5ff96bbbfe50fc1c47bf20a0. Compare reports six commits ahead and zero behind master. Both post-merge push workflows passed: CI 48717585549 and Security 48717585616. Security all four jobs passed including history/current secret scan, Ubuntu image security, static analysis and prompt regression.
- Fresh exact-head pull-request workflows: 14/14 success; 29/29 jobs success; no non-success workflow steps in returned job records. CI run 48722425693 Python 3.12 job 149771833036: 936 passed, one skipped, three warnings (+5 from prior candidate). Protocol run 48722425717 job 149771832590: 63 passed. Hierarchy run 48722425819 job 149771832795: 45 tests passed; logged authored benchmark hierarchy lexical 24/24, semantic 24/24, overview 12/12, outer passed=true.
- Fresh semantic log confirms known compression lexical 9/12, global 10/12, hybrid RRF 8/12, partition 11/12; later-authored all 12/12. Aggregate compression passed=false, partition diagnostic passed=true, independent holdout verified=false, semantic verified=false, production approved=false. Semantic artifact 16490549851 exists and is unexpired with API digest sha256:20dcd667e520bb75e89b0ea89c0a2195f7a0fe668d9e9da54d152660c8cdc4a1. This checkpoint verified the log and artifact metadata only, not ZIP bytes. Hierarchy workflow exit code is based on hierarchy acceptance, not the separate compression verdict.
- Retrieval load all three sizes, transaction A/B all three sizes, ordinary mixed three sizes, sustained mixed four combinations, real-model concurrency, security, container, recovery and retrieval Quality Gate all passed. The separate PR #22 transport diagnostic did not run on this head: its pull-request paths filter excludes the unchanged diagnostic files, and the master-to-candidate compare contains none of its four watched paths. Do not count the historical diagnostic as a fresh run. Retain #15 and #21 open; no evidence of root cause or permanent fix.
- Next acceptance gates: (1) owner approval of the exact source editions, rights, attribution and frozen representative passages; (2) two genuinely independent human readers, blind to predictions and one another; (3) compliant operator-controlled private compute for both unchanged suite and four-method compression evaluation; (4) verify per-work and aggregate quality results against existing floors, preserve original compression failure, no candidate promotion or threshold tuning; (5) exact-head regression and artifact verification after any subsequent code change, then decide squash merge. If GitHub-hosted-only constraint persists, first obtain explicit approval for a separately reviewed public-data evaluation design; do not bypass the private CI guard or upload private labels.
- M05b remains technically accepted for this head only, semantic acceptance blocked; PR #18 stays draft. M06b waits for M05b; M07-M09 remain quality blocked; M10 deferred. Master unchanged; no code, transport default, timeout, ranking, gate or production status changes. Do not dispatch duplicate unchanged workflows.

## M05b reconciled onto accepted retrieval diagnostic master — 2026-12-11

- Live master bcbf047 verified after PR 22 squash; push CI run 48717585549 and Security run 48717585616 both completed successfully.
- Reconciled preferred draft PR 18 as 3884812a096522ac5ff96bbbfe50fc1c47bf20a0 with parents 13af2fd and bcbf047. Recursive tree comparison of common base, both parents and merged tree verified all 77 non-governance candidate changes and five non-governance master changes, with both governance documents combined. Blob counts base 336, master 339, candidate 411, reconciled 414; no mismatches. Non-force expected-head ref update succeeded; live PR head/base verified. Initial full-tree creation failed; smaller verified overlay succeeded without overwriting either parent.
- Fresh workflows on new head not yet listed at first inspection; previous fourteen successes are historical only. Require all applicable exact-head regressions including transport diagnostics. No duplicate dispatch or merge before quality gates.
- Issue 9 still lacks owner-approved source editions/rights, two actual blind human submissions and compliant compute; original compression gate failed. M06b dependency hold and M07-M09 quality blockers unchanged. Keep PR 18 draft, preserve alternatives and transport issues. No runtime ranking/default/gate changes or production approval.

## PR #22 10k retrieval transport diagnostic merged — 2026-12-11

- Exact candidate dd800cfdf15a2f387c4d15068a281b45a0bade26 on 508040e: 6/6 workflows, 14/14 jobs, no skipped steps. Standard CI 48714308116 Python 3.12 job 149744946776: 666 passed/1 skipped/3 warnings. Retrieval diagnostic 48714308296 and 100k regression 48714308114 both arms passed; security, container, disaster recovery passed. No outstanding review threads. Squash merged #22 as bcbf04785bd9e49da1be14634e6e59479a400d2f; live master and all seven changed blobs verified identical to accepted head. Postmerge CI 48717585549 and Security 48717585616 in progress at inspection; require both before further integration.
- Independently downloaded four artifact ZIPs and verified SHA-256 against GitHub API metadata: 10k default 16487383281 (0cd4b755739ad945f0e0e67e20b1afff4fef459dea6a71cf29d37ce2aa454185), no_keepalive 16487089250 (e41279a0b380425e8c6193b652d7366611c7804618313e343856f718179648dc); 100k default 16488405025 (715ba4b1e1bc904be929b6e3d444bcb15670114231850fb8834bbd4ffe1dd814), no_keepalive 16486819655 (b83387b2fa740411b3a0e16334a3438d711767ba9bab4696d2b343bc76f45f97). All six expected files each, benchmark and collector exit codes 0, no failures. 10k each 1280 measured queries (four modes x four levels x80), zero invalid, guarded recall 1.0 at all levels, original comparison passed. Default 20-worker legacy_guarded->combined_guarded p95 250.891->95.668 ms, no_keepalive 330.503->145.702 ms. Each arm 1920 HTTP 200 server records including warmup/diagnostics; max .042749s/.036658s, zero >=5s. Resource TSV 5/7 samples, no unavailable marker.
- 100k each guarded/optimized 400 reads/15 upserts/5 deletes, five cycles, eight workers, all passed. Default read p95 3666.691->2244.647 ms, write/verify 4187.867->2458.659 ms, refresh ratio .397264. No_keepalive read p95 4337.872->3429.588 ms, write/verify 5475.182->4209.510 ms, refresh ratio .511860. Each arm 840 HTTP 200 records, max 1.434836s/1.919679s; resource samples 32/47, no unavailable marker. Total 5520 server records, zero >=5s and 91 resource samples. Separate hosted runners, observer overhead, no per-request correlation or proof of client receipt, causal fix or transport superiority. Preserve original EBADF and ReadTimeout evidence; #21 and #15 stay open. No default, retry, timeout, workload, gate or runtime change.
- M05b #18 exact 13af2fd previously 14/14 latest attempts, 931 tests and 63 protocol tests; original compression false, independent holdout unverified. Now master advanced: wait for accepted push CI/security, then reconcile preferred candidate if necessary preserving all diagnostic changes and prior history. Do not rerun alternate PRs or merge on technical success alone. Issue #9 preliminary rights screening is not source/edition approval, frozen corpus, two actual blind readers or approved private compute. M06b dependency gate and M07–M09 quality blockers unchanged, M10 deferred. No production approval. Documentation checkpoint on audit branch, separate from tested master.


## M05b acceptance-contract and capacity audit — 2026-12-11

- Live check: PR #18 exact head 13af2fd, base/master 508040e, draft and technically mergeable; all fourteen pull-request workflows completed successfully. PR #17 remains preserved. Issue #9 still has no owner-approved exact source or two actual blind human submissions. Reattempted all six proposed immutable Wikisource revision URLs; none could be opened in this audit, so no new edition/rights verification, text extraction or source freeze is claimed.
- Code-level acceptance contract (exact #18): scripts/benchmark_book_semantic.py exits according to the authored hierarchy verdict only (semantic >=18 of 24, not worse than lexical, overview >=9 of 12). The separate compression comparison does not change that exit status. scripts/book_selection_challenge.py requires complete valid rows, >=2 hits per case, and aggregate hits >= both first-k and lexical; scripts/book_semantic_compression.py also requires exactly 48 scorer pairs and passing global/RRF comparisons on both suites. Preserve the known RRF 8/12 failure against lexical 9/12. Workflow success is not compression success.
- Private real-book suite is a distinct V1 lexical versus V2.2 windowed lexical salience test, not real-model semantic hierarchy or abstractive verification: src/books/review_protocol.py calls analyze_book, summarize_windows and reduce_windows; no semantic scorer in this gate. The fixed rubric in src/books/real_book_suite.py requires three works, two genres, six chapters, >=12 unanimously important sentences overall, >=80% resolved fraction, conservative precision and recall per work, and macro conservative F1 no regression. Four excerpts per chapter, not per work. The private compression comparison uses the pinned semantic scorer and reports metrics rather than authenticating reviewers or automatically approving production.
- New analytical capacity check for interpreting future frozen human labels: let I_c be agreed-important sentences and n_c be all sentences in chapter c. Both lexical selectors emit at most min(4,n_c) final excerpts per chapter. For a work, H = sum(min(4,I_c)) is an optimistic upper bound on important hits, and H/sum(I_c) bounds recall. With two chapters containing >=4 sentences each, eight final selections are required; at least seven must be important for 80% conservative precision. More than ten agreed-important sentences in that work makes 80% recall impossible even for ideal ranking; 9 in one chapter and 1 in the other bounds recall to 5/10. The actual partition/window constraints can lower the ceiling further. These are mathematical examples, not corpus measurements. Apply only after independent submissions are frozen; do not instruct readers to hit a target count, reselect passages, change caps, change rubric or discard failures to pass. Record capacity limitations separately from ranking failures.
- Compute constraint: existing private CLI explicitly rejects GitHub Actions before opening inputs. Preserve this guard. User uses GitHub-hosted compute; no private execution environment or exception approved. A future hosted-only public-corpus design needs a separate decision on exact source rights, reader consent, annotation disclosure and retention, isolated pinned runner inputs, blind labels frozen before predictions, sanitized output and independently reviewed threat model. Public source status alone does not authorize uploading private labels. Do not implement or invoke a workaround or expose data to hosted jobs under the current agreement.
- Next: source approval and two actual reviewers remain mandatory; retain existing shared-label handoff if both readers agree before review. No extra generic tooling, no repeated unchanged CI, no runtime, ranking or threshold changes, no merge. M06b remains dependent on M05b; M07-M09 quality blocked; M10 deferred. This is a planning-only acceptance-contract audit, not new benchmark execution or production acceptance.

## M05b exact-head semantic artifact audit — 2026-12-11

- Semantic artifact 16485267409 independently downloaded and ZIP SHA-256 verified against GitHub metadata: 8032a5f578bff92736d6e3908ffda217f733b86a5fd7a8d02f794f2c844ef55e. It contains book-semantic.json with complete=true, structural benchmark passed=true, 24/24 lexical hits, 24/24 semantic hits and 12/12 overview hits across the authored 3-book/12-chapter fixture; pinned model BAAI/bge-reranker-v2-m3 revision 4fbe71308d6800b0dc717b8c148c8d399deb909d.
- Compression diagnostic in same artifact: known semantic_global 10/12, hybrid RRF 8/12 (failed), semantic_partition 11/12; later-authored fixture each method 12/12. Shared scorer: 48 pairs, 1192 input tokens, 3689.44 ms. Aggregate compression_comparison.passed=false, semantic_verified=false, production_approved=false, independent_holdout_verified=false. Do not promote partition method from disclosed authored cases or tune against known labels. These figures are diagnostic only, not independent book acceptance.
- Exact-head workflows remain 14/14 and jobs 29/29 success; Standard CI 931 passed/1 skipped/3 warnings, review protocol 63 passed. Retrieval 10k rerun passed; original EBADF failure preserved. Master 508040e unchanged. PR #18 remains draft because owner-approved sources/rights, actual two independent blind reviews, private local execution and original quality gates are outstanding.

## M05b exact-head CI recovered; owner evidence and source-rights gate remain — 2026-12-11

- Live master remains 508040e774c275a0ec19a78b1c473f50070d685c. PR #18 exact head 13af2fda4fd5a6cc563221f28268ed7bd5afcbe2, technically mergeable but draft. Latest exact-head runs: 14/14 workflows success after targeted rerun of only failed 10k Retrieval job; Standard CI Python 3.12 931 passed/1 skipped/3 warnings; review protocol 63 passed; semantic 45 passed. Hierarchy 24/24 and overview 12/12, but original compression comparison still false and independent_holdout_verified=false. All 10k/50k/100k Retrieval runs pass on attempt 2; Transaction A/B all scales pass. No runtime/default/timeout/transport/quality-gate changes.
- Retrieval 10k attempt 1 original artifact 16483704100 remains retained and SHA-256 verified (149119013a6f0f3ab54801774363451c2e441cc5fde6d7531c1cff554e99f6d9); combined_guarded at 20 workers/broad route hit httpx/httpcore ReadError EBADF. Targeted attempt 2 artifact 16486462932 independently verified SHA-256 d34babbd4a1a088a8efdd5269024201cb61768d89dc22980ffa8fa9012d66663. Four modes x four worker levels x80 = 1280 queries, zero invalid, failures=[], original_comparison_passed=true; guarded recall 1.0 at every level. At 20 workers guarded p95 legacy 455.325 ms vs combined 189.492 ms. Recovery is one successful same-head attempt, not proof of root cause/permanent fix. Issue #21 remains open; duplicate #20 closed as duplicate. Issue #15 remains open separately.
- Preliminary rights screen for proposed three-work/six-chapter Wikisource pilot: official Vietnam consolidated IP law Art 27(b)-(c) gives ordinary literary works life + 50 years, expiring 24:00 Dec 31 of the expiry year (https://congbao.chinhphu.vn/tai-ve-van-ban-so-11-vbhn-vpqh-38786-43592#page=23). Museum source supports Trần Trọng Kim died 1953 (economic-rights term would have ended 31 Dec 2003 if no special category/co-authorship); VnExpress and HCMC university journal support Hồ Biểu Chánh died 1958 (term would have ended 31 Dec 2008). Wikisource policy requires public domain or compatible license and source-level license indication (https://vi.wikisource.org/wiki/Wikisource:Quy_%C4%91inh_ban_quyen). This is preliminary screening only: exact six revision pages, page tags, source edition, scan/transcription/editorial additions, attribution/share-alike and other jurisdictions remain unverified. Moral rights persist. No source text downloaded, frozen, or modelled.
- Owner checklist remains mandatory: approve exact editions/revisions and rights basis; freeze contiguous passages and hashes privately before predictions; two actual independent blind readers complete unchanged labels; verify reviewer independence outside the CLI; run private local CLI and preserve private evidence; pass unchanged hierarchy and compression gates. Synthetic fixtures and declared reviewer IDs do not authenticate real people or rights. Issue #9 updated with sources and limits. No source/labels/reviewer identities in GitHub/CI.
- Decision: keep PR #18 draft; no merge despite 14/14 technical workflows because M05b quality acceptance is still blocked. M06b waits; M07–M09 remain quality blocked; M10 deferred. No production approval.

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

Earlier sections are historical snapshots; current status above takes precedence.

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

Earlier sections retain historical evidence.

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

Earlier sections are historical snapshots; current status above takes precedence.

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

### M03 dependency and failure evidence preflight

- M02 squash tree is identical to the accepted M02 candidate tree.
- Squash has one parent, the previous M01 master.
- Master CI and security after M02 merge both passed.
- Ordinary mixed run 48218440857 passed 10k and 50k, failed 100k.
- Job 148012139099: guarded mode, four workers, one cycle, 80 reads.
- Four initial readers hit ReadTimeout in mixed_workload at cycle zero.
- Reader elapsed times ranged from 5297.22 to 5298.38 ms.
- Read lock wait p95 2079 ms and hold p95 1601 ms.
- Write lock wait p95 4583 ms and hold p95 2285 ms.
- These are observed timings, not proof of a connection-pool root cause.
- Sustained run 48218441016 passed all four jobs on the archive.
- Transaction A/B run 48218440797 passed all three sizes.
- M03 remains blocked by ordinary mixed transport failure.
- Source parity: index transaction, RW lock and combined tests are already on master.
- Prefix compact BM25 and embedding caches are already integrated through M02.
- Mixed runner imports existing retrieval require_ci and transport diagnostics.
- It also uses AdvancedRAG and HashEmbeddings already present on master.
- Compatibility script imports the same CI guard.
- Profiler tests import the mixed runner; restore them together.
- Restore four deferred settlement tests alongside the accepted transport tests.
- Preserve the three ordinary sizes and four sustained matrix combinations.
- Preserve three transaction optimization comparisons and the original thresholds.
- Keep pinned Qdrant, no hidden retries, no timeout changes or default promotion.
- Proposed isolated diagnostic: matched ordinary 100k workload with both transport modes.
- Keep complete cycle results and failures, with separate cleanup diagnostics.
- Use existing worker and reader counts and fresh isolated collections.
- Do not treat successful reruns as proof of a resolved intermittent root cause.
- M03 benchmark code staged only after master security passed.
- Require fresh independent M03 gates before considering squash merge.

| Group | Current state |
|---|---|
| M01 | Merged; post-merge checks passed |
| M02 | Merged; post-merge CI and security passed |
| M03 | Independent acceptance candidate; mixed stability unverified |
| M04–M06 | Waiting on dependencies |
| M07–M09 | Model quality blockers |
| M10 | Planned |

Earlier sections are historical snapshots; the current integration status above takes precedence.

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


### M02 dependency preflight — verified file-level references

- Historical range: 8abd58e to e0a0bad, 56 paths across seven commits.
- M01 squash: 71 changed paths, one commit over the old master.
- File names, change types and change counts match the accepted PR comparison.
- Preserve the pinned recovery workflow and existing scanner configuration.
- Embeddings implementation matches the archived historical M02 checkpoint.
- Retriever and AdvancedRAG differ from both the checkpoint and merged M01.
- Review those two files together with cache reuse and lock semantics.
- Retriever imports compact_bm25, sparse_bm25, adaptive_hybrid and lexical_coverage.
- These four modules and their tests are the first dependency closure set.
- Include Vietnamese operations fixtures, parity and quality comparisons.
- Later load runner imports qdrant_transport_diagnostics and HashEmbeddings.
- Real concurrency runner imports require_ci, operations evaluation and source_key.
- Review these dependencies before choosing archived benchmark revisions.
- Do not transplant M03 mixed-write code into M02.
- No assumption of complete dynamic or transitive dependency closure.
- Post-squash master CI and security completed successfully.
- Source staging authorized by passing master checks.
- Require independent load tests at 10k, 50k and 100k before M02 merge.
- Use only GitHub-hosted compute, with no weakened acceptance threshold.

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


Historical entries below describe their original checkpoints; the current integration status above supersedes earlier statements that no module has merged.

**Consolidation checkpoint:** see [Repository Consolidation 1.0](repository-consolidation-v1.md). This file preserves historical integrated-branch results; the M01 candidate contains only the security/transaction/recovery checkpoint and runtime overlay. Other module rows are historical evidence, not merged or independently accepted. M01 is merged; subsequent modules are not merged. P0 modular acceptance precedes further feature expansion.

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | 4bb1789: retrieval 10k/50k/100k and transport A/B PASS; ec991ab repeated 10k diagnostic 6/6 PASS; sustained 10k/20 guarded read fails with Bad file descriptor; intermittent root cause unresolved |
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
| Book | Disk graph query Phase 2C | 4/4 integrated tests pass |
| Book | Graph crash recovery | 4/4 integrated tests pass |
| Book | Graph scale | 64/256 nodes benchmark integrated and workflow passes |
| Core | Sustained mixed read/write | 4bb1789: 3/4 jobs PASS; 10k/20 guarded reader fails with ReadError / Bad file descriptor; lifecycle diagnostics candidate pending |
| Book | Budget-aware extractive selection | 6/6 selector tests pass; real-tokenizer 36/36 valid vs 30/36 lexical; section-aware A/B 122/144 vs 106/144; private review protocol 8/8 tests pass; independent labels still needed |
| Reasoning | Automatic entity extraction | Leading conditional correction accepted; integrated suite green |
| Reasoning | Cross-book entity resolution | Reviewed literal-pair pilot 12/12 synthetic tests PASS; no automatic merging or semantic certification |
| Reasoning | Relation inference, cross-book synthesis, deep review generation | Not implemented |
| Reasoning | Multilingual NLI | Baseline 27/36; clause 31/36; relevance 31/36, one false entailment; MiniLM rejected: 16/36, 9 false entailments on V2 |
| Reasoning | Router | 50/64; balanced 4/16, 20/20 negatives, zero wrong successful; rank attribution 12/12 failures diagnosed; packed-context rejected (4/4 positives, 3/4 nulls, 1 wrong); alternative QA 23/24 vs 19/24, one wrong accepted, screen FAIL; locked replay 50/64, one recovered and one regressed; no net positive gain |
| Reasoning | Local generation | 64-token Qwen 4/4 valid, 5/12 important hits vs 8/12 each matched lexical method; gate failed |
| Core | Standard CI | 4bb1789: 1327 passed, 1 skipped, 3 warnings, 16 subtests; all supported Python jobs and lint pass |
| Book | Duplicate-safe constrained decoder / matched budget diagnostic | Six new tests pass; matched 64-token diagnostic complete; both lexical methods 8/8 feasible hits, Qwen 5/8 |
| Reasoning | Alternative NLI 2mil7 | V3 31/36, 3 false accepts; V2 27/36, 1 false accept; rejected for production; private reviewer protocol 12/12 tests PASS; locked local scoring functional tests PASS (5 new, 47 NLI tests total); actual private review pending; bounded scoring functional 5/5 PASS (52 NLI tests total); authored model gates remain FAIL |
| Production | Static analysis | PASS on 30f313a; Bandit 0 findings |
| Production | Historical secret inventory | Integrated CI report verified, 7 historical / 0 current, 7 locators, owner adjudication pending |
| Production | Ubuntu compatibility and cross-image service rollback | Isolated V4/V1 PASS; integrated Ubuntu compatibility 26 tests PASS on 30f313a |
| Production | Container security, historical secret review | Integrated Ubuntu container and docker-security PASS on 4bb1789; historical secrets gate still failed |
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

## a033e46 acceptance and disk/RAM matched benchmark
19 completed, 14 passed, 5 failed. Python 3.12 1188 passed, 1 skipped, 16 subtests; long-form 344 passed, including four disk session tests. Qdrant and sustained 4/4. Add three alternating-order matched RAM/disk trials (240 queries per mode per round), exact baseline parity, setup and query p95, bounded separate-connection writer contention probe and actual reviewed update after reader close. Strict functional gate, no speed threshold or promotion. Synthetic small graph only; no large-scale or simultaneous multiwriter claim. Use existing long-form workflow and artifact. Next P0 alternative NLI model independent evaluation, router, local generation, security/container; P1 scale and concurrency. No merge, no gate relaxation.

## 6cc829a acceptance and scale/recovery integration
19 completed, 14 passed, 5 failed. Python 3.12 1188 passed/1 skipped; long-form 344 passed. Parallel matched disk/RAM benchmark passed including writer contention. Scale experiment 2628151 run 47788043922: 14 tests passed; 64 nodes/32 edges/240 queries and 256 nodes/128 edges/1000 queries, zero mismatches. RAM versus disk query times 263.674/289.472 ms and 2405.285/2806.914 ms; setup 99.125/92.598 and 375.108/345.855 ms. Python traced allocation peaks similar, not RSS. Source-backed synthetic labels only. Disk slower at repeated queries; retain RAM default and disk opt-in. Five dependency blobs match. Import exact recovery test and scale script, extend existing long-form workflow and artifact, no branch-only workflow. Four recovery tests passed previously and in scale run; integrated CI pending. P0 next: alternate NLI evaluation on disjoint sources, router, local generation, security/container and independent real-book quality; no repeated tuning on exposed NLI set. P1 graph schema versioning and larger workload, no production claim. No merge, no gate relaxation.

## 6cc829a acceptance and alternate NLI candidate
19 completed, 14 passed, 5 failed. Standard Python 3.12 1188 passed/1 skipped; long-form 344 passed. Matched disk/RAM 1440 queries, zero mismatch, writer blocked, reader unchanged, rollback verified, write after close true. RAM mean setup 3.220 ms, query total 7.906 ms per round; disk mean setup 2.867 ms, query total 7.963 ms; synthetic four-node graph only, no production speed winner. Add isolated MiniLM L6 candidate (MIT, XLM-R, pinned revision 6ebbd64, independently published weights SHA256, pinned-revision repository metadata validated for other allowed assets). Compare same baseline and candidate on 36 new authored pairs across 12 domains, exact split disjointness, same per-label/false entailment gates. Not independently reviewed or representative; candidate asset lock inventory captured for future offline pinning, not production approval. Existing failing baseline step and gate unchanged; candidate step runs even if baseline quality fails. Local generation six modes still fail (86 unit tests pass), router/security/container remain P0. Keep draft; no merge.

Candidate fixture preflight correction: replace two domains that overlapped the calibration split with new authored ceramics-workshop and printing-press triplets. Exact id/domain/premise/hypothesis disjointness checked across all 36 new rows against both prior files before final integration. No claim of independently human-reviewed data. Preserve graph scale/recovery changes.

## 0768f9e acceptance and budget-aware extractive candidate
19 completed, 13 passed, 6 failed. Standard Python 3.12 1192 passed, 1 skipped, 16 subtests; long-form 348 passed, four recovery tests integrated and graph scale workflow passed. NLI V2 completed: baseline 25/36, 7 true accepts, 2 false; MiniLM 16/36, 6 true accepts, 9 false (contradiction 1/12). Reject MiniLM; no promotion or relabeling. Sustained 100k/20 failed ReadTimeout, other three passed. Add opt-in budget-aware lexical selection: bounded enumeration of safe exact excerpts (max 696 combinations), prefer original lexical shortlist coverage, enforce serialized output budget, never truncate evidence or restore quarantined material. Five synthetic tests in existing long-form CI. This is separate extractive candidate, not model generation recovery or automatic fallback. Original local-generation gate remains failed, benign heading still requires review. P0: independent NLI evaluation with stronger candidate, local generation quality, router, security/container, sustained transport diagnosis. P1: evaluate excerpt quality with independent sources and actual tokenizer; no production approval, no merge.

## 5aee6b9 acceptance and typed evidence location correction
19 completed, 14 passed, 5 failed. Python 3.12 1197 passed, 1 skipped, 16 subtests; long-form 353 passed, including 5 budget-aware selection tests. Sustained and Qdrant workflows pass; intermittent transport root cause unresolved. Router 18/21 jobs pass, all 12 real shards complete; regression 25/32 (balanced 2/8), holdout 13/16 (balanced 1/4), attribute 12/16 (balanced 1/4); negatives 20/20 and zero wrong successful answers. Failure attribution: 7 consensus disagreements, 7 selection/answerability gaps, no retrieval gap in failed positives. Fix concrete typed shadow verifier defect: equal numbers in different unit contexts could be bound to the wrong occurrence; require unique exact reader text occurrence and a single numeric match at identical source offsets, reject ambiguous repeated spans and partial numbers. Eight regression cases. Existing calibration procedure, thresholds, main consensus decoder, access/budget policy and gates unchanged; typed candidate remains shadow-only. This is a correctness fix, not a demonstrated quality gain. Next: inspect recalibrated results, independent stronger NLI and local generation evaluation, security/container remediation; no merge or production approval.

## 6caf982 acceptance and multilingual NLI candidate V3
19 completed, 14 passed, 5 failed. Standard Python 3.12 1205 passed, 1 skipped, 16 subtests; long-form 353 passed. Router remains 25/32 regression, 13/16 holdout, 12/16 attribute; balanced 4/16, zero wrong successful answers, 20/20 negatives. Exact numeric occurrence correction passed CI, but typed shadow recovered zero on all three; do not tune on exposed sets or promote. Evaluate mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 (MIT; same architecture, alternate multilingual training, not proven stronger), pinned revision 08e97d4626c80790e50f75da74ed1fecfda644af, published safetensors SHA256 7c8e29f1115986d032e92b0fbaa0bdef1062a46f658b08705f237c05014a8541, all seven allowed assets checked against pinned upstream metadata. V3 36 authored examples, 12 topics, exact disjointness from V1, calibration and V2 checked before inference; compare frozen baseline and candidate, require unchanged strict gate on V3 and exposed V2 regression. Replace recurring rejected MiniLM step, retain historical script/evidence and original NLI gate. Five split tests; no new workflow or default model. New authored data is not independent human review. P0: NLI, balanced evidence selection, local generation, security/container; transport intermittent root cause remains. No merge, no gate relaxation.

## 7dcf0f2 acceptance and NLI model supply-chain hardening
19 completed, 14 passed, 5 failed. Standard Python 3.12 1210 passed, 1 skipped, 16 subtests; long-form 353 passed. NLI 2mil7 V3: 31/36 (11 entailment, 12 neutral, 8 contradiction), true accepted 11, false accepted 3; baseline 27/36, true accepted 9, false accepted 4. V2 regression 27/36, true accepted 5, false accepted 1. Both strict gates fail; retain research candidate only. Security run 47847413835: static analysis three B615 (two local load calls without explicit revision, one dynamic snapshot revision); seven history Gitleaks findings, current files clean; pip-audit clean in docker-security, image/rootfs Trivy fail, prompt regression passes. Container base alternative still fails. Lock six MiniLM and seven 2mil7 public asset inventories from verified CI artifacts/logs (47793166088, 47847413668); validate exact revision, architecture and entire offline manifest at candidate loader boundary before any model import/load; literal pinned revision per supported model and candidate download. Six tests (three revision cases, unknown, architecture, verification error) in current workflow. No scanner suppression or exceptions, no quality gate changes. Public hashes may be flagged by historical secret scanning; do not claim clearance until checked. Trust verified CI inventory and private cache; no signatures or concurrent mutation protection. P0 next: static analysis acceptance, independent human-reviewed NLI set and genuinely new model/evidence approach, Router, local generation, security/container; no history rewrite, no merge.

## db66a2e acceptance and graph SQL hardening
19 completed, 14 passed, 5 failed. Python 3.12 1216 passed, 1 skipped, 16 subtests; long-form 353 passed. Six new NLI manifest tests pass; actual V3 31/36, 3 false accepts and V2 27/36, 1 false accept unchanged. Security run 47856052178: no B615 findings remain; six B608 medium/medium findings in graph RAM/disk query construction; seven historical Gitleaks findings and current files clean. Correct prior static analysis reporting: B615 count was not the total graph SQL findings. Existing SQL concatenation used fixed scope fragments or bounded placeholders, not established exploitable injection. Replace with literal parameterized SQL for seeds and neighbor expansion in both sessions; RAM edges use indexed source probes, filter target membership, sort original ordinal; no user string interpolation. Four synthetic filter regressions exercise both sessions, source parity, unknown phrase rejection and slot integrity. Existing exact parity, rollback, scale and writer contention benchmarks remain unchanged. No scanner suppression, no gate relaxation, no merge. New query performance unverified; compare existing A/B and scale reports. P0: static-analysis acceptance, historical secret owner review, container remediation, NLI independent reviewed dataset, Router and local generation quality. Production blocked.

## 8259625 acceptance and real-tokenizer extractive budget comparison
19 completed, 14 passed, 5 failed. Python 3.12 1220 passed, 1 skipped, 16 subtests; long-form 357 passed. Bandit zero findings, static analysis PASS; all four SQL regressions and graph parity/scale/recovery workflow PASS. Security still fails seven historical Gitleaks findings (current files clean) and container scans. Local generation quarantine_select 4/4 pilot, 3/4 holdout (benign heading omitted), model compression 6/12 vs first-k 6/12 and existing lexical 9/12; lexical-global 8/12 known and 10/12 prior fresh vs existing lexical 9/12 and 12/12 respectively; six matrix jobs fail. Preserve gates and quarantine. Budget-aware lexical fast path returns exact preferred shortlist when it fits, avoiding exhaustive enumeration; fall back to existing bounded subset search only when over budget. Add matched diagnostic using same real Qwen tokenizer without additional neural inference: 12 authored windows (known, prior fresh, new authored), caps 64/128/256, two selectors, 72 attempts, exact evidence, valid coverage, hits, serialized token count and elapsed time. Three new tests (one fast path, two diagnostic). Existing local-generator and long-form workflows only; report separate from original generation verdict. No new semantic or quality approval; no claim of independent human review. P0: local generation, balanced reasoning, independently reviewed NLI, historical secret review and container; transport root cause still unresolved. No merge, no suppression or gate relaxation.

## d174355 acceptance and section-aware extractive candidate
19 completed, 14 passed, 5 failed. Standard Python 3.12 1223 passed, 1 skipped, 16 subtests; long-form 360 passed; local unit tests 94 passed; Bandit 0 findings. Real-tokenizer diagnostic complete, 72 attempts: lexical 30/36 valid, budgeted 36/36; at 64 tokens 6/12 vs 12/12 valid and 12/36 vs 22/36 important hits; at 128/256 both 12/12 valid and 28/36 hits per cap. 64-token summed elapsed 18.25 vs 43.28 ms; no speed claim. Original six generation jobs fail. Existing outline baseline had higher coverage than global ranking in previous compression tests. Add opt-in section-aware budget selector using original outline centrality and title overlap, one preferred safe excerpt per partition, exact duplicate handling; reuse existing fast path and bounded overbudget search, no change to default selector or gate. Partition coverage refers to preferred shortlist, not guaranteed after budget reduction. Matched diagnostic on 16 authored windows (12 previous, 4 new), 3 caps, two selectors, 96 attempts, same Qwen tokenizer, zero new neural inference, no new workflow. Six tests, preserve existing 72-attempt comparator. No independent human review or quality claim until evaluation; no promotion. P0: local generation and balanced reasoning recovery, NLI independent review, container/history remediation; no merge, no gate relaxation.

## 9617855 acceptance and private budget review protocol
19 completed, 14 passed, 5 failed. Python 3.12 1229 passed, 1 skipped, 16 subtests; long-form 366 passed; local generation unit tests 100 passed; Bandit zero findings. Section-aware real-tokenizer A/B 96 attempts complete, each method 48/48 valid; important hits at 64/128/256 tokens budgeted 30/38/38 of 48, section-aware 32/45/45 of 48; aggregate 106/144 vs 122/144 (+11.11 percentage points). Authored passages only, selected section coverage may change with budget. Keep both opt-in methods; no default promotion. Add private source-bound review comparison with two complete reviewer declarations, exact immutable source/edition/unit/caps/method digest, no labels passed to selection, all-window preflight, explicit abstention, quarantined important retained in recall and unresolved selections in conservative precision. CLI uses UTF-8 bytes only, Python API accepts trusted versioned tokenizer counter; no external calls or private source/labels in CI, exclusive output file. Eight synthetic tests integrated in existing long-form workflow; actual independent review not yet performed. No new workflow or model. Owner must verify rights and independent reviewers; no claimed identity verification. P0 local generation, balanced reasoning, independent NLI, history/containers. No gate relaxation or merge.

## b8799d7 acceptance and rendered-budget constrained decoder
19 completed, 14 passed, 5 failed. Python 3.12 1237 passed, 1 skipped, 16 subtests; long-form 374 passed, private budget review 8/8; Bandit zero findings. Router real shards 12/12 complete, 50/64 answerable, balanced 4/16, 20/20 negatives, zero wrong successful answers; joint and typed recover zero. Local generation six matrix jobs fail; benign quoted heading remains quarantined, no automatic restoration. Concrete decoder gap: legal ID sequences can be short while exact rendered excerpts exceed output cap. Compile the existing finite language only from selections whose serialized exact excerpts fit the same real tokenizer budget, bind payload IDs/cap, fail closed if none, retain final validation and original EOS/ID checks. Four regression tests (feasible paths, no feasible, source mismatch, roomy parity); no default model change, no repair or quarantine change. Add separate 64-token real-model diagnostic on four previously authored windows, four additional bounded calls inside existing quarantine_select job, original 256-token gate and holdout unchanged. This is budget correctness, not demonstrated salience/semantic gain. Independent human-reviewed books and NLI still blocked on actual labels; history/container security unresolved. No merge or gate relaxation.

## 600c1bb acceptance and CI regression recovery
19 complete, 13 pass, 6 fail. Python 3.12 1240 passed, one failed, one skipped, 16 subtests; all three Python test jobs fail. Long-form 374 passed; Bandit zero. Rendered-budget trie regression test uses unhashable list prefix in dictionary membership; fix test to use tuple, retain assertion that forbidden paths cannot be generated and all feasible paths complete. Production decoder unchanged. CI pending. Historical secret locator experiment b52fbb7 run 47988854193: lint passed but test collection failed because lightweight install lacks langchain_core imported by shared conftest; scanner and artifact steps skipped. Correct targeted environment separately; no scanner bypass or waiver. Coverage V2 remains research only (147/180 vs 145/180); private independent review still pending. Restore CI first, then verify locator report, container remediation, NLI/Router/local-generation quality. No merge.

## 0214e54 acceptance and integrated historical locator review
19 completed, 14 passed, 5 failed. Standard Python 3.12 1241 passed, 1 skipped, 16 subtests; Python 3.11 and 3.13 pass; long-form 374 passed; Bandit zero. Rendered-budget decoder regression recovered, local-generation unit suite 104 passed, tight 64-token real model diagnostic 4/4 structurally valid but 5/12 important hits versus first-k 6 and existing unconstrained outline 12; original generation gate still fails. Outline is not a matched 64-token comparator. Do not promote model. Historical locator experiment 86944eb run 47992966183: lint and 7 tests pass; scan and artifact upload pass, 7 historical/0 current, 7 unique locators, artifact 16137004197; final gate fails as designed. Read exact historical source locations with metadata-only output: NLI finding 1377ea2 line18 matches a current NLI manifest SHA256 literal, nearby model asset inventory and verification call; three intelligent-router workflow findings occur in actions/cache steps, key fields; likely noncredential contexts, not an independent adjudication. Other three findings are smoke OPENAI_API_KEY, README API_KEYS, localhost deployment auth example; actual validity/revocation not verified. Keep all seven unresolved for owner review, no automatic exception. Integrate exact tested locator script/tests/docs and add locator-only artifact generation after unchanged original Gitleaks history/current steps in existing Security acceptance; existing failures remain authoritative. No additional workflow or model download. Container scans still 11 distinct IDs, both Python audits clean. Coverage V2 research only (147/180 vs 145/180). P0 next: owner review/revocation as needed, container remediation, independent NLI/book quality, Router and generation. No history rewrite, scanner exclusion or merge. Integrated CI pending.

## Matched decoder budget comparison candidate design
On accepted 0214e54 local generation run 47992934243, direct matched comparison of the same four bridge/seed windows at 64 tokens: Qwen 5/12 important hits, Budget-aware 8/12, Section-aware 8/12; all 4/4 valid per method. Lexical methods each render 236 total tokens, model rendered token count not logged separately. The previous 12/12 unconstrained outline is not budget matched. Keep Qwen unpromoted. Candidate excludes duplicate stripped-text combinations from trie before inference and adds post-inference matched comparator with hindsight feasible-subset ceiling, no additional neural calls. Six new synthetic tests; add decoder tests to long-form workflow. Preserve original gates. Base daca6ff integrated historical secret locator. The candidate was held until its 19 workflows finished; integration acceptance follows below. No production claims, no merge.

## daca6ff acceptance and integration of matched budget diagnostic
19 completed, 14 passed, 5 failed. Python 3.12 1248 passed, 1 skipped, 3 warnings, 16 subtests; Python 3.11/3.13 and lint pass; long-form 374 passed. Security run 47999135839: static analysis zero findings, history scan 7 and current scan 0, locator inventory reports 7 unique locators and production_approved=false; locator-only artifact 16139214056 uploaded (1573 bytes). Seven original inventory tests included in Standard CI. This accepts the inventory process, not the findings. Owner must independently classify and rotate/revoke actual credentials where appropriate; never publish raw secret material or bypass original scan. Container and original security gates fail. Local generation run 47999135923: 104 unit tests pass; 64-token diagnostic complete and 5/12 important hits, no quality gain. Integrate reviewed candidate e3a8ba8's eight-file change on the completed daca6ff base in one commit: duplicate stripped-text trie filtering, matched budget scoring and hindsight ceiling, public trie API regression, six new synthetic tests, decoder tests included in long-form suite. No additional model calls or workflow definitions; existing generation acceptance remains strict. Candidate has not run in CI yet. P0 next: verify six new tests and real-tokenizer diagnostic, resolve history/container findings, independent NLI and real-book review, balanced reasoning and local-generation quality. No merge or production approval.

## 1d7518d acceptance and reviewed cross-book entity resolution pilot
19 complete, 14 pass, 5 fail. Python 3.12 1254 passed, 1 skipped, 3 warnings, 16 subtests; all Python and lint jobs pass. Long-form 399 passed (expanded test scope); local generation unit tests 110 passed; Bandit zero findings. Matched tight-budget report in run 48003253005: four windows, 12 gold important sentences, exhaustive feasible subset hindsight ceiling 8 (2 per window), Qwen 5 hits/233 rendered tokens, Budget-aware and Section-aware each 8 hits/236 tokens, all methods 4/4 valid. Do not optimize exposed four cases further or promote model; remaining quality gate failed. Advance a bounded cross-book entity resolution prerequisite from Master Plan: rebuild reviewed bindings and propose same-topic cross-work literal matches using existing NFKC/casefold normalization without accent stripping. Two digest-bound complete distinct reviewer declarations, agreement on same/different entity or unresolved, exact claim/edition/evidence preserved, limit 256 pairs and omission counts, no transitive closure or automatic entity/attribute merging. Twelve synthetic tests, integrated existing long-form workflow, no added inference or workflow. This is a review protocol, not automatic alias discovery or independently verified identity. P0 blockers retain priority: NLI, balanced router, local generation, actual independent book review, history adjudication and container. No gate relaxation, no merge, no production approval.

## 554704c acceptance and retrieval worker lifecycle diagnostics
19 completed, 13 passed, 6 failed. Python 3.12 1266 passed, 1 skipped, 3 warnings, 16 subtests; all Python and lint jobs pass; long-form 411 passed, entity resolution 12 new tests accepted; Bandit zero findings. Retrieval 48011644212 fails 10k combined_guarded in delete_collection with httpx.ReadTimeout; 50k/100k pass. Empty request diagnostics, no proof of recall regression or transport root cause. Qdrant transport A/B and sustained pass. Prior cleanup finally could mask primary failures and drop a completed measurement. Add lifecycle phase logging, preserve first primary exception, attempt delete/close once, retain completed measurement only in failure diagnostics; all cleanup failures remain fatal. Five tests, existing retrieval gate tests now included in retrieval workflow. Same corpus, workload, timeout, model, transport and acceptance criteria. No retries or production changes. CI pending. P0 restore retrieval stability and retain NLI, balanced router, local generation, real independent book review, history and container blockers. Entity resolution is reviewed literal proposal only. No merge or production approval.

## e9ce6c6 acceptance and balanced reader rank attribution
19 complete, 14 pass, 5 fail. Standard Python 3.12 1271 passed, 1 skipped, 3 warnings, 16 subtests; all versions and lint pass; long-form 411 passed. Five new retrieval lifecycle tests pass; retrieval 48018601259 all 3 sizes PASS, sustained and Qdrant A/B PASS; intermittent transport root cause not established. Bandit 0 findings. Router 48018601044 all 12 real generation shards pass, three aggregates fail: regression 25/32, holdout 13/16, attribute 12/16; short 16/16 lexical 16/16 balanced 4/16 broad 14/16; 20/20 negative abstentions, zero wrong successful. Add authored-only post-dispatch reader rank diagnostic mapping exact expected-source single-sentence gold fragments to existing score IDs, classify gold threshold deficits, nongold top rank and QA ambiguity, count negative qualification; report unsupported or missing cases explicitly. Ten synthetic tests, existing workflow only, zero new inference or model assets, no runtime/threshold/gate change. This is failure attribution, not quality recovery. Keep all P0 blockers and independent source review outstanding. No merge or production approval.

## fdb1d8a acceptance and packed-context reader pilot
19 completed, 14 passed, 5 failed. Python 3.12 1281 passed, 1 skipped, 3 warnings, 16 subtests; all Python versions and lint pass; long-form 411 passed; Bandit zero findings. Retrieval 48024662270, sustained and Qdrant A/B PASS. Router 48024662551 twelve inference shards completed, three quality aggregates fail: 50/64 positives, balanced 4/16, 20/20 negative abstention, zero wrong accepted. Ten rank attribution tests pass. All 12 failed balanced cases contain exact single-sentence gold. Semantic gold rank 1 in 10/12, QA 4/12, both top gold 3/12. QA gold below threshold 8/12 and semantic 5/12; 6/16 reader-routed negatives semantic top qualifies, 3/16 QA top qualifies. Avoid lowering existing thresholds or tuning exposed acceptance cases. Implement new paired packed-context QA pilot with the locked current reader, two source orderings and exact unique single-sentence span binding, minimum margin, dev-only negative ceiling (including wrong positive selections), 4 development and 4 disjoint evaluation domains, 16 authored groups, 80 encoded pairs once in existing regression shard 0. Nine synthetic tests. Separate screen requires 3/4 or better positives, 4/4 nulls, zero wrong and improvement over pairwise. No runtime/quality gate change, no model download or workflow definition added. Independent human review still outstanding; no promotion. Other P0 blockers unchanged. No merge or production approval.

## d0a256a acceptance and alternative QA model screen
19 completed, 14 pass, 5 fail. Python 3.12 1290 passed, 1 skipped, 3 warnings, 16 subtests; all Python jobs and lint pass; long-form 411 passed; Bandit 0 findings. Retrieval, sustained and Qdrant A/B PASS. Router 48029961364 12/12 real shards pass, three aggregate gates fail: 50/64 answerable, balanced 4/16, 20/20 negatives, zero wrong successful. Packed-context completes 80 pairs, both pairwise and packed 4/4 positives, 3/4 nulls, 1 false accept; reject, remove routine packed inference only, preserve tests and historical implementation. New isolated pinned mDeBERTa QA candidate MIT ~1.11 GB with exact published weight SHA256 and verified six-file snapshot metadata, no pickle/remote code. Same calibration set and unchanged scoring policy; matched 24 evaluation groups per model (8 prior, 16 new authored), 144 evaluation and 24 calibration pairs total, sequential loading in separate process only once in regression shard 0, no new workflow. Separate diagnostic artifact and strict screen; no production model or threshold change. Seven new tests; CI pending. Metadata verified during provisioning, offline lock of all assets pending actual run. New authored labels not independently reviewed; no quality claim until actual inference. History/container, NLI, local generation and real-book independent review remain P0. No merge or production approval.

## 346c84a acceptance and locked QA candidate replay
19 completed, 14 pass, 5 fail. Standard Python 3.12 1297 passed, 1 skipped, 3 warnings, 16 subtests; all Python and lint jobs pass. Long-form 411 passed, Bandit 0 findings, retrieval/sustained/Qdrant PASS. Router 48073640649 all 12 real shards pass, three aggregate gates fail. Alternative QA actual-model report: baseline 9/12 positive and 10/12 null, 2 wrong, mDeBERTa 11/12 positive and 12/12 null, 1 wrong; 19/24 vs 23/24 correct, 3012.86 vs 6851.24ms per 72 evaluation pairs. Candidate improves but fails zero-wrong gate; no promotion or threshold tuning. Lock six actual verified SHA256 assets. Replace routine candidate screen with once-per-run replay of candidate against same authored scope-checked evidence choices in all 12 shards, unchanged semantic selection and exact consensus; check source literal, score IDs and original aggregate integrity, retain nonreader baseline. Separate artifact in existing regression aggregate job, original gates unchanged; extend aggregate job timeout only to accommodate one model load. Eight synthetic tests, CI pending, no new workflow; offline replay does not certify actual runtime budget, scope implementation, latency or semantic correctness. P0 NLI, balanced reasoning, local generation, history/container and independent book review remain. No merge.


## 368fdfe acceptance and integrated Ubuntu runtime candidate
19 completed, 14 pass, 5 fail (NLI, Router, local generation, old container candidate, Security). Python 3.12 1305 passed, 1 skipped, 3 warnings, 16 subtests; long-form 411 passed. Retrieval, sustained and Qdrant A/B PASS. Eight new QA replay tests accepted. Locked reader replay remains 50/64 answerable, one recovered and one regressed; no net positive gain; original router acceptance still fails. Do not promote reader or tune exposed cases.
Item 58 accepted isolated V4 48073141734: 12 model comparisons, 26 recovery tests and four verified collections, zero findings in Python audit and image/rootfs HIGH/CRITICAL scans; artifacts 16173887211 and 16173967061. Item 60 accepted isolated cross-image rollback V1 48090496363: actual Debian→Ubuntu→Debian, five clean journal phases, exact point IDs/payload/vectors unchanged at both read-only transitions (matching digests), three synthetic documents after writes, Qdrant/Redis unchanged, two API replacements. Candidate image audit and both Trivy scans zero. Artifacts 16181362362 and 16181631764. This is a quiescent service image switch with synthetic data, not cross-image encrypted archive portability or production-scale rollback; vulnerable Debian comparator is not approved as fallback. Source parity reviewed: changes from 554704c through 368fdfe are router/retrieval benchmark scripts, fixtures, tests, docs/workflows, not application src or Compose or requirements. Revalidate actual latest PR image regardless.
Item 61 Integrated Container Security: stage accepted Ubuntu digest and full recovery dependency install as default Dockerfile on draft PR only. Keep Security acceptance secret history/current scan, locator review, Bandit and prompt job byte-identical; replace only docker-security runtime-specific checks with validated Ubuntu checks, verify actual default image, package inventory of system interpreter (explicit absence check if zero Python distributions), venv audit including recovery packages, both original Trivy HIGH/CRITICAL scans and unchanged Compose smoke. Existing Container base candidate acceptance check changes from rejected Bookworm experiment to full integrated Ubuntu model/recovery gate: same default Dockerfile, full scans, 12 model comparisons, 26 tests, four verified collections and evidence ownership checks. Historical Bookworm failure retained in records; no scanner exemptions or quality threshold changes. No new routine workflow. Changes staged from exact PR head; advance draft only with expected-head lease. Integrated acceptance pending, history seven findings independently blocked, no production approval, no merge or master modification. Next: inspect integrated gates, resolve regressions, owner adjudication of historical credential locators, NLI/router/generation and independent real-book quality.

## Prepared follow-up candidate after integrated Ubuntu update (historical preparation)
368fdfe: 19 complete, 14 pass, 5 fail; standard CI 1305 pass, long-form 411, Bandit 0. Router replay 84 cases, 32 replayed, 253 pairs, 14326 input tokens, 6 locked assets, 50/64 positives, balanced 4/16, 20/20 nulls, zero wrong, one recovered and one regressed. Candidate replacement rejected. Remove routine rejected replay from next accepted change; retain implementation and original quality gates. 30f313a contains integrated Ubuntu runtime and active CI; preserve it without advancing the branch during that run. Prepared private NLI reviewer protocol: 12 distinct authorized sources/36 exact-offset unlabeled pairs; two complete digest-bound declarations, reject prior normalized overlap and unresolved/class-incomplete labels; caller-provisioned matched scorers receive only unlabeled pairs, existing fixed NLI gate. Local preparation/status CLI, 12 synthetic tests. Actual locked model execution and independent labels still outstanding. No additional inference or workflow, no release approval. Candidate untested and not integrated.

## 30f313a integrated acceptance and NLI review protocol integration
19/19 complete, 14 pass, 5 fail. Standard CI 48098076267 Python 3.12 1305 passed, 1 skipped, 3 warnings, 16 subtests; lint and all Python versions pass. Long-form 48098076240: 411 passed. Integrated Ubuntu container run 48098076175 job 147589560544 PASS, 26 tests, pip-audit zero and both Trivy scans zero HIGH/CRITICAL. Security 48098076218 docker-security 147589561939 PASS, both scans zero, Bandit 0, prompt PASS; only secrets job fails (7 historical, 0 current, 7 locators). Accept container gate for this commit, not release certification. Retrieval 48098076233 job 147589561875 fails combined_guarded at 10k, 20 workers balanced route, ResponseHandlingException caused by ReadError / Bad file descriptor; 50k and 100k pass, Qdrant A/B and sustained pass. Distinct from earlier cleanup timeout: actual query failure, no completed measurement for failed mode. Root cause unproven; keep P0, no timeout/retry/default transport or workload change. Other failures: NLI, Router, local generation. Integrate prepared 484cf35 NLI review protocol and remove routine rejected QA replay; restore aggregate timeout 15 min, preserve original quality gate, scripts and tests. 12 synthetic protocol tests; exact source offsets, 12 domains, 36 cases, two digest-bound complete reviewer declarations and original fixed NLI evaluator; private prepare/status CLI, injected scorer comparison API. No real independent reviews, no verified scorer model identity or local model CLI yet. New CI pending, no new inference/workflow; no merge. Next P0: investigate recurring retrieval query transport failures on matched repeated load; owner adjudication of 7 historical secret locators; authorized independent source review and fixed-model evaluation; balanced reasoning and local generation recovery. Keep integrated container security regression gates.


## 2026-12-09 — ec991ab acceptance, repeated transport and private locked NLI scoring
19 complete, 15 pass, 4 fail (NLI, Router, local generation, historical Security). Python 3.12 1317 passed, 1 skipped, 3 warnings, 16 subtests; lint and all Python jobs PASS; long-form 411 PASS. NLI job 147610850089: 42 protocol/diagnostic tests PASS including 12 private reviewer protocol tests; real-model quality remains failed. Integrated container acceptance and docker-security PASS; secrets job fails. Retrieval 48104058112 10k/50k/100k PASS, sustained and transport A/B PASS. Item 62 accepted: repeated 10k run 48103901577, three paired rounds alternating order, default 3/3 and no_keepalive 3/3, six complete reports, no retries, unchanged workload and gates, artifact 16188046016. No demonstrated transport advantage or root cause, retain default runtime and failure attribution. Item 04 restored latest guarded benchmark acceptance; item 37 remains partial. Item 61 accepted integrated container; history owner adjudication remains separate, no history rewrite.
Item 63 private NLI reviewer protocol accepted functional 12/12 tests, no independent human labels. Item 64 locked private NLI scoring: refactor existing actual-model candidate loader into unlabeled 36-pair scorer, keep literal revisions, asset manifest verification, local-only safetensors, architecture/label checks, 512 token cap and unchanged fixed evaluate gate. Private score CLI requires complete two-reviewer agreement, exact baseline/candidate revision roles, verifies both manifests before inference, uses offline flags, refuses GitHub Actions private scoring, outputs exclusive private 0600 report with model revisions/manifests/timings and existing quality metrics, nonzero exit on failed quality. Both real public authored models still execute same scorer in existing NLI workflow, no added inference or workflow. Five synthetic tests added, pending CI. Private actual model execution requires authorized source excerpts and independent reviewer declarations in a trusted offline environment; never upload them to CI. Asset identity is lock matching, not independently verified provenance, human independence or rights. No promotion or threshold tuning. Next: verify refactor parity and functional tests, obtain authorized independent labels, resolve NLI/router/generation and historical credential review. No merge or master change.

## 2026-12-09 — bounded locked scoring follow-up (prepared candidate)
Verified ec991ab 19/19 completed, 15 pass, 4 fail. Standard CI 1317 passed, 1 skipped, 3 warnings, 16 subtests; retrieval 48104058112 3/3 size jobs pass; repeated transport 48103901577 PASS (three paired rounds, six complete reports). Keep original default and intermittent root cause open. NLI independent reviewer protocol accepted synthetically; 2mil7 public gate still fails (V3 three false accepts, V2 one). Current PR ddf4958 includes locked scoring refactor and active CI; do not interrupt or overwrite. Candidate item 65: preflight all 36 encoded pairs per model before first forward, max 512 tokens, no truncation, preserve order and existing latency calculation, cooperative 180s per model encoding/forward budget (not loading or hard cancellation), fail without partial scoring. Five tests including final-pair overflow and deadline boundaries; no added model calls/workflow, no changes to acceptance thresholds. Candidate not integrated or CI-tested. Continue independent authorized source/label collection; actual review and model quality not certified. P0 historical credentials, NLI, router, local generation, real book quality and transport observation; keep Ubuntu regression gates. No merge.


## 2026-12-09 — ddf4958 acceptance and bounded scoring integration
19/19 workflows complete, 15 PASS / 4 FAIL (78.95%); no queued or running checks for this head. Standard CI 48206355170: Python 3.12 1322 passed, 1 skipped, 3 warnings, 16 subtests; all Python jobs and lint pass. Long-form 48206350401: 411 passed. NLI 48206350650: 47 functional/diagnostic tests PASS (5 additional locked scoring tests); actual baseline pilot 27/36, V3 candidate 31/36, V2 candidate 27/36; baseline and candidate quality steps still FAIL. No real independent labels. Router 48206350663: all 12 generation shards pass but 3 aggregate gates fail; balanced 4/16 (2/8 regression, 1/4 holdout, 1/4 attribute). Local generation 48206350491: all six modes fail original acceptance; do not mistake separate diagnostic/pilot success for full gate. Security 48206350534: static analysis, prompt regression and docker-security pass, secrets gate fails (7 historical / 0 current). Container 48206350427, retrieval 48206350452, sustained and transport A/B pass; intermittent transport cause remains unresolved.
Item 64 locked scoring functional acceptance recorded; item 65 bounded scoring candidate 1a7a960 is a direct descendant of ddf4958. Integrate its exact code and five tests, with this updated plan, on the draft PR using expected-head check; no added inference, workflow, or relaxed gate. The 180-second deadline is cooperative, excludes model loading/asset verification, and cannot interrupt a hung native call. Item 65 pending current-head CI and real-model run. P0 sequence: bounded scoring functional and unchanged public-gate comparison; obtain authorized private excerpts and two genuinely independent reviewers; fixed-model independent NLI evaluation; historical credential adjudication/rotation where necessary (no broad allowlist or history rewrite); balanced reasoning and local-generation recovery using disjoint review data, then real-book quality acceptance. P1 automatic entity alias/relation inference after quality gates; P2 cross-book synthesis, deep review generation, production acceptance. Do not promote candidates, merge or claim production acceptance. GitHub-hosted CI only; no private excerpts/reviewer labels uploaded.


## 2026-12-09 — 4bb1789 acceptance and mixed lifecycle diagnostics
19/19 complete, 14 PASS / 5 FAIL (73.68%). Standard CI 48209658117: Python 3.12 1327 passed, 1 skipped, 3 warnings, 16 subtests; all Python jobs and lint pass. Long-form 48209658401: 411 passed. NLI 48209658711: 52 functional/diagnostic tests pass, five new bounded-scoring tests accepted; actual baseline 27/36, V3 31/36 and V2 27/36, authored model gates still fail. Item 65 functional acceptance only; no independent labels or private real-model acceptance. Container and docker-security PASS; security history remains 7 historical/0 current. Retrieval 48209658522 and transport A/B 48209658150 (4/4 jobs) PASS. Sustained mixed 48209658000: 3/4 jobs PASS, 10k/20 job 147982322273 fails guarded read during mixed_workload, reader submission index 12, elapsed 373.17 ms, ResponseHandlingException caused by httpx.ReadError / Bad file descriptor; legacy completed, no proof of rollback or recall regression and no verified transport root cause. Router and local generation remain failed.
Item 66 mixed lifecycle diagnostics: preserve primary workload exception if delete, journal close or store close fails; attempt all three cleanup operations exactly once even on cleanup failure, reject completed measurement if cleanup fails, retain completed measurement only under failure diagnostics, capture zero-based failed cycle index. Five new synthetic tests (three parameterized cleanup failures, primary preservation, clean success) in existing test_mixed_phase_profiler suite. No retry, timeout, workload, transport default, runtime source or gate change; no additional benchmark workflow. This is diagnostic hardening, not a fix for Bad file descriptor. CI pending. P0 continue transport root-cause observation, independent authorized NLI labels and real book review, historical credential adjudication, balanced reasoning and local generation. Do not promote or merge; no production acceptance.


## Repository Consolidation & Modular Integration 1.0 — staged acceptance
Owner request supersedes prior no-master-change instruction only for independently accepted dependency-closed modules, via sequential squash PRs; never merge PR #1 or a blocked module. Archive ea95934 verified identical to original development head; 171 commits retained. Master baseline 4459ee1. PR #4 M01 initial be927d8, 69 changed files: standard tests 384 pass/1 skip, lint F401, DR 26 pass/four collections; historical secret scan 7, current 0; quality/container pending at initial review. Audited all 24 changed runtime source blobs, 21 identical; backup_operations exact archived lint fix; coupled retriever/advanced_rag cache and lexical features deferred to M02. Package manifests, Docker/Compose and security workflow exact archived identity. Restore pinned Qdrant source/target recovery service and revalidate; stage seven exact owner-disposition fingerprints from PR #3 head 172ec45 (its fresh Security run 48213792726 PASS, history/current 0) and matching owner record, no broad exemptions; deployment placeholder use remains operational verification, current M01 security not yet accepted. M01 repair staged on integration/m01-acceptance-repair-v1; no master merge until fresh exact candidate gates pass and applicable blocker review. See docs/repository-consolidation-v1.md.

| Group | Dependency | Integration state |
|---|---|---|
| M01 Security / transaction / DR | master baseline | PR #4 initial tests partial PASS, repair candidate staged; NOT eligible for merge |
| M02 Retrieval performance | M01 | next, requires coupled retriever/AdvancedRAG changes, caches and guards, fresh quality/load |
| M03 Transaction optimization / mixed load | M01, M02 | blocked intermittent transport; mixed lifecycle diagnostics still require acceptance |
| M04 Knowledge Library | M01–M03 | waiting dependency closure, recovery/replay |
| M05 Book semantics, structure, summaries, review | M02/M04 as required by imports | waiting, independent semantic acceptance distinct |
| M06 Book graph, entity resolution | M05 | waiting, graph/index/crash evidence |
| M07 Multilingual NLI | M05 evidence interface if used | blocked model quality and independent labels; functional locked scoring not semantic acceptance |
| M08 Intelligent Router | M02 and M07 where required | blocked balanced reasoning/aggregate gates |
| M09 Book generation | M05/M07 where required | blocked real-model quality |
| M10 Relation inference and deep synthesis | M05–M09 as required | not yet implemented/accepted |
Module boundaries provisional until full diff, local imports, fixtures, packaging, migration and security verified on each exact candidate. No squash merge in this audit. Master stays unchanged until an eligible module exists; after each squash, verify master and stage next dependent group. Do not delete archival branches or close PR #1/PR #3/issue #2. GitHub-hosted compute only.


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
