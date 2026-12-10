# M05 — Independent real-book review handoff

Status: pending real human review. Do not treat automated fixture tests as independent annotations.

## Owner preparation
Select authorized prose before viewing predictions: at least three distinct works, two genres, six representative chapters in total. Verify edition, provenance and rights separately. The existing suite limits remain unchanged. Store local source.json in a private directory; never commit source, labels, or bundle to GitHub.

Input: {"works":[{"genre":"fiction","work":{"work_id":"...","title":"...","edition":"...","source_url":"...","rights_basis":"..."},"chapters":[{"key":"...","title":"...","text":"..."}]}]}. Placeholder example only, not an accepted corpus.

```sh
python -m scripts.book_real_suite prepare --input source.json --out bundle.json
python -m scripts.book_real_suite template --input source.json --reviewer-id reader-a --out a.json
python -m scripts.book_real_suite template --input source.json --reviewer-id reader-b --out b.json
```

Send identical frozen bundle.json and only the corresponding blank template to each actual independent reader. Do not show predictions or the other reader's answers. Ask each to replace every empty label with important (essential to main idea), other (incidental), or uncertain (ambiguous). Do not edit IDs or digests. No automatic labels.

```sh
python -m scripts.book_real_suite assemble --input source.json --review-a a.json --review-b b.json --out reviews.json
python -m scripts.book_real_suite score --input source.json --reviews reviews.json --out metrics.json
```

Files are exclusively created with private permissions in an operator-controlled directory. The CLI is disabled in GitHub Actions. The tests use synthetic data only. Assembly checks complete labels, exact digests, distinct declared identities and original review preflight. It cannot authenticate human identity or independence. Owner verifies source rights, independent reviews and exact frozen corpus; preserve private evidence. Do not upload source or labels in CI. Report metrics only after owner verifies evidence.

Unchanged rubric: >=80% resolved fraction, conservative precision and recall per work; macro conservative F1 no lower than V1; at least 12 agreed important spans total. This is extractive salience acceptance, not entailment, abstractive semantic quality or production approval.

## Compression diagnostic
Accepted hierarchy on 27567ee: lexical 24/24, semantic 24/24, overview 12/12. Known compression: global semantic 10/12, lexical 9/12, hybrid RRF 8/12. Fresh authored fixture: global and RRF each 12/12. Aggregate comparison failed due to known RRF regression. Retain the diagnostic and thresholds, no promotion. Do not tune against these disclosed labels and present the same data as independent holdout. Future compression changes require a new independently selected evaluation before any promotion.

## Private compression review — partition candidate

Freeze each independently selected authorized work using the same source and chapter metadata as the suite. For compression CLI, save one work as a local JSON object with keys work and chapters (not the multi-work suite envelope). Do not show predictions or known diagnostic labels before freezing. The compression bundle has its own digest; the suite's review records cannot be silently reused with a different digest. Have the two independent readers fill the corresponding blank compression templates.

```sh
python -m scripts.book_compression_review prepare --input work.json --out compression-bundle.json
python -m scripts.book_compression_review template --input work.json --reviewer-id reader-a --out compression-a.json
python -m scripts.book_compression_review template --input work.json --reviewer-id reader-b --out compression-b.json
python -m scripts.book_compression_review compare --input work.json --review-a compression-a.json --review-b compression-b.json --model-dir /private/pinned-snapshot --include-partition --out compression-metrics.json
```

The pinned local reranker snapshot must pass existing manifest and revision checks; do not download or infer in CI using private text. Templates contain blank labels only. Compare keeps global, RRF and lexical methods, adds partition only when explicitly requested, and uses the original safe-source selection cap and pair/token/deadline budgets. Review records and metrics remain private. Both CLI preparation and comparison are disabled in GitHub Actions; CI tests explicitly isolate synthetic fixtures. No automatic source or independence certification, no release approval. Existing original compression failure remains a blocker. Do not use this comparator alone to certify the multi-work gate.

### Reuse a predeclared common salience rubric without relabeling

Before collecting either review, declare that the same essential-sentence labels on the frozen suite will be used for both extractive summary and compression comparisons. If that was not declared before review, keep the separate compression templates above. The operator must verify reader consent, rights and chronology independently; a CLI flag is not proof. The export command validates both complete suite submissions, compares the entire source bundle to the compression source, copies labels unchanged, binds the compression digest and preflights safe-source coverage. For a selected work, use the identical work.json (work and chapters from source.json), not edited passages.

```sh
python -m scripts.book_real_suite export-compression-review --input source.json --review-a a.json --review-b b.json --work-id WORK_ID --reader a --predeclared-common-rubric --out compression-a.json
python -m scripts.book_real_suite export-compression-review --input source.json --review-a a.json --review-b b.json --work-id WORK_ID --reader b --predeclared-common-rubric --out compression-b.json
python -m scripts.book_compression_review validate --input work.json --review-a compression-a.json --review-b compression-b.json --out preflight.json
```

The preflight command is model-free; compare also preflights before model construction. Preserve the original suite, submissions, digest and outputs privately. This is an operational handoff, not an independent additional dataset or a quality gate pass. Do not use generated labels or upload private inputs to CI.
