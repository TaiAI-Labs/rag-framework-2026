# Private budget selection review

Compare Budget-aware 2.0 and Section-aware 1.0 on caller-authorized book
chapters, without uploading the text or labels to GitHub Actions. The owner
must confirm source rights, edition and genuinely independent human reviewers.
The protocol verifies the source-bound digest and complete label coverage, not
human identity, independence, rights, or semantic entailment.

The lightweight CLI needs no model or GPU. Its 64/128/256 budgets are **UTF-8
bytes**, not Qwen tokens. A trusted Python caller may supply a local tokenizer
counter and its explicit versioned unit_id to both prepare and compare; the
counter identity is declared, not cryptographically attested.

Input JSON contains work (work_id, title, edition, source_url, rights_basis)
and chapters (key, title, text). Keep files in a private operator directory.

```sh
python -m scripts.book_budget_review prepare --input source.json --out bundle.json
python -m scripts.book_budget_review compare --input source.json --review-a a.json --review-b b.json --out metrics.json
```

After prepare, each reviewer independently labels every sentence ID in
bundle.source.chapters[].sentences[] as important, other or uncertain.
Each review JSON has reviewer_id, bundle_digest (the top-level digest), and
labels (an object mapping every sentence ID to its label). Do not reveal model
predictions before reviewers freeze their labels. Keep all source and reviews
out of public repos and CI. Outputs use exclusive local creation.

The comparison preflights all windows, retains quarantine and exact source
references, reports abstentions rather than silently skipping windows, counts
quarantined important sentences in recall, and counts unresolved selections
in the conservative precision denominator. Each method uses the same maximum
three excerpts and the same serialized output cap; actual excerpt counts may
differ. The report is descriptive, not production acceptance. Evaluate several
authorized works and genres independently; do not optimize against their
exposed test labels. CLI byte results must not be pooled with tokenizer results.
