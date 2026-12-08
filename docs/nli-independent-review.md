# Private NLI reviewer handoff

Select 12 authorized source excerpts with distinct domains, source IDs and text.
Prepare three unlabeled proposals per domain. Input JSON: sources records
(domain, source_id, edition, rights_basis, text), proposals records
(id, domain, start, end, hypothesis). Offsets are Python Unicode code-point
offsets into the exact source text. No labels or predictions in input.

Run locally in a trusted private directory:
```sh
python -m scripts.nli_independent_review prepare --input input.json --out bundle.json
python -m scripts.nli_independent_review status --input input.json --review-a a.json --review-b b.json --out status.json
```
Each reviewer independently supplies reviewer_id, bundle_digest, labels
(mapping every ID to entailment, neutral, contradiction or uncertain).
Review only the given premise/hypothesis. Do not force judgments to balance
classes. If a domain lacks all three classes, create a new bundle and repeat
review. Exact normalized overlap with four old fixture files is rejected;
paraphrase leakage and independence still require operator review.

The comparison API accepts two caller-provisioned scorers, receiving only
unlabeled premise/hypothesis tuples after full agreement and class coverage.
It uses the existing 36-case NLI evaluator at fixed margin 0.5 and strict
floors, including zero false entailments. It does not provision or verify
models or guarantee scorer identity; no automatic model integration.
An actual model run with locked local assets remains necessary. Synthetic
tests are protocol tests, not independent labels. Keep inputs/outputs out of
GitHub and CI. No production approval.
