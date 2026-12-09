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
