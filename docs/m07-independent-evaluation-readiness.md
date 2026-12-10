# M07 — independent Vietnamese NLI evaluation readiness

Date: 2026-12-10. Research planning only. No model, source data, labels or workflow staged. M05b remains the critical path.

## Exact archived failure evidence

- Archive: ea95934ce3444019d3268f8ae04604bed4ad7013.
- Run: https://github.com/TaiAI-Labs/rag-framework-2026/actions/runs/48209658711 ; failed job 147982323509. Re-read original job log.
- Evaluator src/core/nli_evidence_pilot.py blob a4e02d81ba4a1f95f36f78d8924752029f01d4e8. Existing gate: exactly 36 cases, 12 domains, each containing all three classes; >=10 correct per label, >=10 accepted true entailments, zero accepted false entailments, fixed 0.5 margin. The original benchmark commands and gates remain authoritative.
- V3 authored fixture blob 9800ef9ad6199923dd31895b2fef4cce352ef39b; V2 blob 9ddfb1206ae9dca8d27253108160b224a5d7d06e.
- Workflow .github/workflows/nli-pilot.yml blob 48fb47cce8c2acf646040c1f7451c25423d59208. Locked model benchmark script scripts/benchmark_nli_candidate_v3.py blob 3c4e3e91070f085accae7e52553f512a2aeeb9b1. Baseline MoritzLaurer/mDeBERTa-v3-base-mnli-xnli rev 704310ca0bb8eb15bca150fc1e11083cd423dd02; candidate MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7 rev 08e97d4626c80790e50f75da74ed1fecfda644af. Keep original locked asset manifests.

| Existing authored split | Correct/36 | True entailment accepted | False entailment accepted | Gate |
|---|---:|---:|---:|---|
| V3 baseline | 27 | 9 | 4 | FAIL |
| V3 candidate | 31 | 11 | 3 | FAIL |
| V2 candidate | 27 | 5 | 1 | FAIL |

| Candidate false acceptance | Gold class | Observed semantic challenge |
|---|---|---|
| v3-cooking_class-1 | contradiction | scope of companion requirement by participant class |
| v3-greenhouse-1 | contradiction | strict less-than boundary vs equality |
| v3-solar_installation-1 | contradiction | direction of comparative frequency |
| v2-textile-1 | contradiction | direction of comparative length |

Baseline additionally accepts v3-railway_signal-1 (conditional scope) and v3-weather_station-1 (comparative frequency) and shares greenhouse and solar failures. This taxonomy is descriptive, not an identified model mechanism; all four candidate false accepts are contradictions. Do not use the exposed gold cases for optimization or call a replay independent.

## External source screening

| Source | Published coverage | Restrictions and limitations | Decision |
|---|---|---|---|
| [XNLI](https://github.com/facebookresearch/XNLI), [Vietnamese config](https://huggingface.co/datasets/facebook/xnli/viewer/vi) | 5,010 test pairs, translated NLI | [CC BY-NC 4.0](https://github.com/facebookresearch/XNLI/blob/main/LICENSE). Candidate [pinned model card](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7/blob/08e97d4626c80790e50f75da74ed1fecfda644af/README.md) describes XNLI validation training and XNLI test evaluation. Not unseen evidence. | No automatic use; possible licensed diagnostic only |
| [ViANLI](https://huggingface.co/datasets/uitnlp/ViANLI) | 1,000 test pairs; 10,012 total; 13 news domains; adversarial human/machine-in-loop | Dataset card CC BY-NC-SA 4.0; need permission for intended use, independent overlap check, and account for annotation method/domain. | Candidate research source, not approved |
| [ViNLI paper](https://aclanthology.org/2022.coling-1.339/) | over 30k human-annotated pairs; 13 news topics | Exact dataset distribution, license and model exposure not established from paper metadata. | Investigate only |

A public download or MIT model license does not establish rights to commercial use of evaluation data. No datasets downloaded, no inference executed. Verify exact release, license, attribution and owner permission first. None is equivalent to blind source-bound book evidence.

## Prospective evaluation design (not yet executed)

1. Retain existing private NLI reviewer protocol at archive docs/nli-independent-review.md, blob 92c659e919243eace609084204f970f68e92547c. Owner-approved source and private compute remain prerequisites. If a public research diagnostic is authorized, pin the dataset revision and content digest, declare purpose/terms, and keep it separate from the existing gate.
2. Pre-register the two exact locked model revisions and fixed gate before any new predictions. Choose new 12 distinct authorized source domains with three unlabeled propositions each; cover condition/role scope, boundary/equality, directional numeric comparisons as hypotheses to investigate, not a hand-coded fix for the disclosed cases. Preserve exact source offsets and independently screen paraphrase/source overlap against prior fixtures and any known training/evaluation datasets. Do not force human labels to balance; if required coverage is missing, freeze a new bundle and repeat independent review before inference.
3. Two actual independent readers complete labels blind; validate agreement/class coverage with existing protocol. No AI-generated gold or retroactive holdout designation. Use the locked local scoring path with no truncation, offline assets, fixed margin and unchanged per-class/false-acceptance gates. Keep private source/labels off GitHub Actions; the existing approved hosted test compute is not an approved private execution environment.
4. Report accuracy, confusion matrix, per-class recall, accepted true entailments, accepted false entailments split by gold class, declared error categories, latency and model/fixture identity. Preserve failed and successful reports. If allowed, a separate public diagnostic can report aggregate metrics without implying independent holdout or production acceptance. Do not recalibrate on test results; do not relax the original strict gate.
5. M07 remains blocked, no integration of model/runtime into master or M08/M09. Recheck dependency-closed scope after M05b acceptance. No extra benchmark solely to replay disclosed failures.

