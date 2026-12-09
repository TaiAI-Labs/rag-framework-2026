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


## Locked local scoring

After independent agreement, provision both exact snapshot directories with only the seven locked files each (existing manifests in src/core/nli_model_manifest.py). Baseline revision 704310ca0bb8eb15bca150fc1e11083cd423dd02; candidate revision 08e97d4626c80790e50f75da74ed1fecfda644af. Verify upstream provenance independently and protect directories from concurrent writes. Preinstall the same trusted CPU torch and Transformers environment before going offline. Run in an operator-controlled local offline environment (not GitHub Actions):

```sh
python -m scripts.nli_independent_review score --input input.json --review-a a.json --review-b b.json --baseline-snapshot /private/snapshots/704310ca0bb8eb15bca150fc1e11083cd423dd02 --candidate-snapshot /private/snapshots/08e97d4626c80790e50f75da74ed1fecfda644af --out comparison.json
```

The command checks reviewer readiness before model loading, role-specific snapshot names and full locked inventories before either scorer runs, then uses the same unlabeled pair scorer as authored CI. Offline flags and local-only loading prevent normal model downloads; use a network-disabled trusted environment for stronger isolation. No remote code, pickle weights or truncation. Output is private/exclusive, may contain case identifiers and labels; do not commit or upload. Exit 1 on failed candidate screen; no production approval even on pass. Model identity means matching the pinned local assets, not proof of independent provenance. No genuine independent labels have yet been supplied. Synthetic tests do not certify semantic quality.


## Matched agreement diagnostic
The same locked comparison now reports strict intersection of both models' entailment acceptance and classification agreement. Disagreement is an abstention, never relabeled neutral. Exact case IDs, labels, fixed margin, acceptance and aggregate consistency are checked before reporting. No extra inference, no change to individual-model acceptance or private candidate screen. On exposed authored V3 run 48206350650, matched reconstruction gave 9 true and 2 false dual accepts, 26/36 correct agreed, 7 disagreements; this fails the existing floors and is not a promoted ensemble. The private report remains private; genuine independent review is outstanding.
