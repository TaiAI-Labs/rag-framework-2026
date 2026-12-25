# M05 — Independent real-book review handoff

Status: pending real human review. Do not treat automated fixture tests as independent annotations.

## Owner preparation
Use a private directory outside the checkout. On Windows install the review extra with `python -m pip install -e ".[review]"`. The writer creates files for the current user and verifies the protected access list on the open handle before writing. If the filesystem cannot enforce those permissions the write fails. POSIX output requests mode 0600. In both cases the destination must be new. Keep exports, download locations, and workspaces separate for each reader.

Select authorized prose before viewing predictions: at least three distinct works, two genres, six representative chapters in total. Verify edition, provenance and rights separately. The existing suite limits remain unchanged. Store local source.json in a private directory; never commit source, labels, or bundle to GitHub.

Input: {"works":[{"genre":"fiction","work":{"work_id":"...","title":"...","edition":"...","source_url":"...","rights_basis":"..."},"chapters":[{"key":"...","title":"...","text":"..."}]}]}. Placeholder example only, not an accepted corpus.

```sh
python -m scripts.book_real_suite prepare --input source.json --out bundle.json
python -m scripts.book_real_suite template --input source.json --reviewer-id reader-a --out a.json
python -m scripts.book_real_suite template --input source.json --reviewer-id reader-b --out b.json
```

Send identical frozen bundle.json and only the corresponding blank template to each actual independent reader. Do not show predictions or the other reader's answers. Ask each to replace every empty label with important (essential to main idea), other (incidental), or uncertain (ambiguous). Do not edit IDs or digests. No automatic labels.

### Optional Vietnamese offline form

After `prepare`, the coordinator can generate a separate blank page for each reader in a private directory.

```sh
python -m scripts.book_real_suite form --input source.json --bundle bundle.json --reader a --out reader-a.html
python -m scripts.book_real_suite form --input source.json --bundle bundle.json --reader b --out reader-b.html
```

The command checks the exact bytes written by `prepare`. Each page contains a file hash, a short suite digest and one reader alias. It loads the work IDs, titles, text and sentence IDs from the selected bundle only after checking its SHA-256. Regenerate both pages and the protocol files if you change the source. Keep the HTML private too. A matching file hash cannot confirm consent, source rights or the identity of a reader.

Once the coordinator verifies permission and the edition, give each reader their own page and the identical frozen bundle. Use separate offline accounts or devices and private download directories. Open the HTML locally in a browser with WebCrypto. Select the bundle, review the highlighted sentence in context and use **Lưu nháp** to save a draft. Check the download before closing the page. Browser downloads inherit the destination's permissions. The page has no autosave or network requests.

To continue, reopen the page, load the same bundle and choose the reader's own draft. **Xuất phiếu đủ mục** becomes available when every sentence has a label. Use the two completed exports, `reader-a-hoan-tat.json` and `reader-b-hoan-tat.json`, as `--review-a` and `--review-b` below. Preserve the originals. If the labels will serve both comparisons, freeze the compression plan and obtain agreement for both uses before review.

### Assemble and score

```sh
python -m scripts.book_real_suite assemble --input source.json --review-a a.json --review-b b.json --out reviews.json
python -m scripts.book_real_suite score --input source.json --reviews reviews.json --out metrics.json
```

Files are exclusively created with private permissions in an operator-controlled directory. The CLI is disabled in GitHub Actions. The tests use synthetic data only. Assembly checks complete labels, exact digests, distinct declared identities and original review preflight. It cannot authenticate human identity or independence. Owner verifies source rights, independent reviews and exact frozen corpus; preserve private evidence. Do not upload source or labels in CI. Report metrics only after owner verifies evidence.

Unchanged rubric: >=80% resolved fraction, conservative precision and recall per work; macro conservative F1 no lower than V1; at least 12 agreed important spans total. This is extractive salience acceptance, not entailment, abstractive semantic quality or production approval.

## Compression diagnostic
Accepted hierarchy on 27567ee: lexical 24/24, semantic 24/24, overview 12/12. Known compression: global semantic 10/12, lexical 9/12, hybrid RRF 8/12. Fresh authored fixture: global and RRF each 12/12. Aggregate comparison failed due to known RRF regression. Retain the diagnostic and thresholds, no promotion. Do not tune against these disclosed labels and present the same data as independent holdout. Future compression changes require a new independently selected evaluation before any promotion.

## Private compression handoff — four methods

For each owner-approved work, use a separate private JSON file with exactly the keys work and chapters (same work metadata and chapter records as above). Freeze the contiguous excerpts before model predictions. Compression and hierarchy have different bundle digests; their label files are not interchangeable.

```sh
python -m scripts.book_compression_review prepare --input work.json --out compression-bundle.json
python -m scripts.book_compression_review template --input work.json --reviewer-id reader-a --out compression-a.json
python -m scripts.book_compression_review template --input work.json --reviewer-id reader-b --out compression-b.json
python -m scripts.book_compression_review validate --input work.json --review-a compression-a.json --review-b compression-b.json --out preflight.json
python -m scripts.book_compression_review compare --input work.json --review-a compression-a.json --review-b compression-b.json --model-dir /private/pinned-model --include-partition --out compression-metrics.json
```

Send identical frozen bundle and only the corresponding blank template to each reader before predictions. Fill every empty value with important, other or uncertain. Validate checks exact compression digest, distinct declarations, complete labels and bounded source plan without loading a model. It reports resolved fraction and quarantine counts, not an acceptance decision. Compare retains legacy three methods unless explicitly opted in to the fourth. All four use shared safe-source scoring, same unique-sentence cap, existing budget and quarantine rules. Keep actual private files off GitHub and Actions; the CLI rejects GitHub Actions before opening inputs. Synthetic tests mock the local environment only. Preserve old RRF failure, independent human floors, rights verification and owner approval; no automatic acceptance or promotion. PR #17 authored partition diagnostic 11/12 known and 12/12 later-authored is not independent holdout evidence.

## Optional shared blind labels (freeze both protocols first)

If the owner chooses a single salience annotation exercise for both hierarchy and compression, freeze the same source and the compression plan **before** either reader sees predictions or supplies labels. Inform both readers that their common important/other/uncertain labels will be used for both tasks. Never retroactively call a previously exposed source an independent holdout. The new plan binds each compression digest and fixed cap to the hierarchy source; it does not attest time or reviewer independence.

```sh
python -m scripts.book_real_suite compression-plan --input source.json --out compression-plan.json
python -m scripts.book_real_suite check-source --input source.json --bundle bundle.json --plan compression-plan.json --model-dir /private/models/4fbe71308d6800b0dc717b8c148c8d399deb909d --out source-check.json
# Only after both readers independently complete a.json and b.json:
python -m scripts.book_real_suite preflight --input source.json --bundle bundle.json --plan compression-plan.json --review-a a.json --review-b b.json --out preflight.json
python -m scripts.book_real_suite compression-export --input source.json --plan compression-plan.json --review-a a.json --review-b b.json --work-id WORK_ID --reader a --out compression-a.json
python -m scripts.book_real_suite compression-export --input source.json --plan compression-plan.json --review-a a.json --review-b b.json --work-id WORK_ID --reader b --out compression-b.json
```

For separate reports, repeat export per work and use exactly matching work.json for compression validation and comparison. Export checks every work and both full submissions. It preserves reviewer declarations and label values (including disagreement), binds the separate compression digest and never generates labels or predictions. Keep all outputs private. The original separate-template route and the existing quality gates still apply.

### Before sending the forms

Run `check-source` on the exact prepared bundle and the frozen plan. It accepts no reviews. It checks the hierarchy's 4,096-byte UTF-8 windows, the 32-sentence limit, the 16-sentence compression windows, quarantined source and the 512-pair limit per work. An indivisible oversized sentence, flagged title or entirely excluded compression window prevents the check from completing. It never ranks sentences or runs a model.

Before opening the tokenizer, the check tests each eligible sentence against the same literal excerpt rules as the comparison. A sentence over 1,600 characters, an embedded control character or a rejected placeholder stops the check at its sentence ID. Repeated sentences retain their original IDs. Quarantined sentences remain excluded from selection and counted in the source. Resolve invalid input before freezing a new bundle and distributing any forms.

The optional `--model-dir` must point to the complete pinned local snapshot. It verifies the asset lock and uses only the tokenizer. It checks the 512-token pair limit and 65,536-token work limit without truncation. For each window it counts the tokens in every eligible full-size selection of distinct sentences, up to three. A window with no feasible selection stops the check. If some variants exceed 1,024 output tokens, `all_outputs_fit` is false. This warns of possible scoring failure. Without the tokenizer the field is null. Neither case authorizes skipping sentences or changing the cap.

Keep the report private. It omits labels, work names and source text. Retain its digests and the original bundle. Any source change requires a new freeze before annotation. The coordinator must verify rights, edition, consent and timing outside the software.

### One local comparison after both reviews

For a shared review, the coordinator can run the two comparisons together and avoid per-work exports. Use the same reader order and a new destination.

```sh
python -m scripts.book_real_suite compare-shared --input source.json --bundle bundle.json --plan compression-plan.json --review-a a.json --review-b b.json --source-check source-check.json --review-check preflight.json --model-dir /private/models/4fbe71308d6800b0dc717b8c148c8d399deb909d --out comparison.json
```

This command checks the exact bundle, plan, reader submissions and input budgets across all works before scoring. It applies the original V1 and V2.2 rubric and evaluates the four frozen compression methods. The local CPU scorer receives safe title and sentence pairs. It loads once and shares each scoring call across the semantic methods. The command checks source and review digests, selections, pair counts and token charges. A failed check or interrupted model call produces no partial comparison file. A completed report may contain a failed quality gate.

Pass both preflight files to compare their complete contents with the recomputed checks before either selector runs. Use the tokenizer-backed `check-source` result from the same snapshot. If a file differs, preserve the evidence and investigate. The original command without either preflight file still runs, but cannot detect drift from an earlier set of reviews.

### Recount a saved comparison

Keep the original source, bundle, plan, reader files, both checks and comparison together in private storage. Use the same local model directory. By default only the tokenizer is opened after the asset inventory is verified.

```sh
python -m scripts.book_real_suite audit-shared --input source.json --bundle bundle.json --plan compression-plan.json --review-a a.json --review-b b.json --source-check source-check.json --review-check preflight.json --comparison comparison.json --model-dir /private/models/4fbe71308d6800b0dc717b8c148c8d399deb909d --out audit.json
```

The audit reruns the deterministic hierarchy and lexical baseline. For each saved selection it checks the original sentence IDs, quarantine, distinct text, window caps, partition boundaries where applicable and token limits. It recalculates counts, precision, recall and F1 from the submitted labels and rejects inconsistent reports. A successful recount can reproduce a failed quality gate.

The private summary reports how many works each method scored below the lexical baseline on important hits and how many could not reach the hierarchy floors even with ideal ranking. It omits titles, IDs of sentences and works, and reviewer declarations. Its digest can still link records. The audit cannot establish how a model ranked the sentences, who submitted labels, when the inputs were frozen, or whether the owner authorized the sources. Keep all files out of GitHub Actions. No automatic acceptance or change to the original compression criteria follows.


### Reproduce the selected sentences with the local model

Two selections may have identical counts and scores even if a sentence ID differs. To check the IDs, rerun the audit with `--replay-model` and a new destination.

```sh
python -m scripts.book_real_suite audit-shared --replay-model --input source.json --bundle bundle.json --plan compression-plan.json --review-a a.json --review-b b.json --source-check source-check.json --review-check preflight.json --comparison comparison.json --model-dir /private/models/4fbe71308d6800b0dc717b8c148c8d399deb909d --out replay.json
```

After the full recount succeeds, the command loads the pinned CPU scorer once and reruns the same comparison on every eligible pair. It requires the entire compression report to match, including the selected sentence IDs for every method and work. A mismatch or interrupted scoring call leaves no replay report. Preserve the frozen files and investigate any difference.

The private `shared-review-replay-v1` summary adds the model revision, pair and token counts and `selected_ids_match` to the audit information. It contains no scores for individual sentences. The original comparison omits raw model scores and the complete ranking, so agreement only demonstrates that the current run reproduced the saved selections and metrics. The original quality gate and all flags for external verification and production approval remain unchanged.

### Check both submissions before scoring

Use `preflight` for a shared review. It checks the exact bytes of the prepared bundle, recomputes the compression plan and validates both complete submissions for every work. It runs no model or selector. Each reader must use a single alias across all works. Scoring an assembled file directly also requires the same pair throughout. Alias comparison applies Unicode NFKC, case folding and whitespace normalization. Control and formatting characters are rejected. Keep each original file unchanged.

The private report lists works in frozen order. It contains counts, per-work agreement, quarantine counts, compression capacity and digests. Compare `review_digest` with the result of `score` and each per-work `review_digest` with the corresponding compression validation. Keep the same reader order. A mismatch means the two calculations used different inputs.

After the labels are complete, `hierarchy_capacity` reports how many agreed important sentences could survive the V2.2 window and chapter partitions with ideal rankings. A true `floors_excluded_by_partitions` means the frozen grouping alone prevents meeting one or both per-work floors. For example, four agreed important sentences among eight required selections cap conservative precision at 50%. Preserve the original result even when this happens. The bound does not predict the actual rankings.

A completed command can report failed label checks. Preserve disagreement and the original sources. Do not change the plan, reviewer labels or thresholds to make them pass. The report omits individual labels and names. Keep it private because its digests can still link records. An operator must separately verify edition, authorization, consent, independent readership and when the plan was frozen. Precision, recall and F1 require the separate scoring step.

## Compression capacity and conservative metrics (diagnostic only)

After both independent submissions are complete, the existing private validate and compare commands also report `selection_capacity`. Its global upper bound counts at most one important sentence per safe unique-text group and at most three groups per window. The partition upper bound uses first safe occurrences and one choice per equal-count partition. Recall divides by all agreed important sentences, including quarantined and unreachable occurrences. Both upper bounds ignore rendered token caps and actual ranking; they are optimistic, not achievable-score promises. If a ceiling is low, report the limitation; do not select new excerpts, alter labels, remove quarantine, increase caps or lower the acceptance threshold after observing it. Keep frozen sources and both original submissions.

Comparison adds precision_conservative (important hits / all selected, including unresolved) and f1_conservative alongside unchanged resolved precision and recall. These fields help interpret disagreement and the selection-budget bottleneck, not certify a real-book or compression pass. The existing hierarchy rubric and original authored compression gate remain unchanged; no additional inference, ranking change or automatic promotion.
