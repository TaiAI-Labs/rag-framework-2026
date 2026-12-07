"""Second alternative NLI model on an authored, exact-disjoint V3 split."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from scripts.benchmark_nli_candidate import score
from src.core.local_model_assets import verify_locked_snapshot
from src.core.nli_evidence_pilot import evaluate
from src.core.nli_model_manifest import nli_manifest

MODEL = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
REVISION = "08e97d4626c80790e50f75da74ed1fecfda644af"
# Public inventory observed in run 47847413668; reproducibility, not quality approval.
_CANDIDATE_MANIFEST = {
    "added_tokens.json": {
        "size": 23,
        "sha256": "fb697283833d25e2c711f1bc37730ecd8b20f4bd5f015db1d84aefe0adc9155a"
    },
    "config.json": {
        "size": 1093,
        "sha256": "bc7b85f164a17c1b007d87fb99d3676f4a4d2e6511d2288dd3f5334dc0f34e6b"
    },
    "model.safetensors": {
        "size": 557652046,
        "sha256": "7c8e29f1115986d032e92b0fbaa0bdef1062a46f658b08705f237c05014a8541"
    },
    "special_tokens_map.json": {
        "size": 173,
        "sha256": "311de3f4eed9d76a43bf0d71f10e62e086ca65ccce9f15d5da0d2098bf519ecc"
    },
    "spm.model": {
        "size": 4305025,
        "sha256": "13c8d666d62a7bc4ac8f040aab68e942c861f93303156cc28f5c7e885d86d6e3"
    },
    "tokenizer.json": {
        "size": 16316151,
        "sha256": "e23095eb61ba944c7be3a5d3e8ec19e37ce7ced0daa03550bde03e83c21b3f8a"
    },
    "tokenizer_config.json": {
        "size": 467,
        "sha256": "25e9f84c6b43da7bff43a0aee8eeee2c8a39d246823d8464b9275ef704eab42f"
    }
}
V3 = Path("evals/nli_vi_candidate_v3/pairs.jsonl")
V2 = Path("evals/nli_vi_candidate_v2/pairs.jsonl")
OLD = (Path("evals/nli_vi_pilot_v1/pairs.jsonl"),
       Path("evals/nli_vi_pilot_v1/calibration.jsonl"), V2)


def read_cases(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_split(cases, previous):
    evaluate(cases, [[0, 0, 0]] * len(cases))
    for field in ("id", "domain", "premise", "hypothesis"):
        if {row[field] for row in cases} & {row[field] for row in previous}:
            raise ValueError("Candidate V3 overlaps prior split")


def run(report):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RAG_NLI_PILOT_ISOLATED") != "1":
        raise RuntimeError("Candidate must run in isolated CI")
    import torch
    from huggingface_hub import snapshot_download

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cases = read_cases(V3)
    validate_split(cases, [row for path in OLD for row in read_cases(path)])
    report["fixture_sha256"] = hashlib.sha256(V3.read_bytes()).hexdigest()
    baseline = snapshot_download("MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
                                 revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
                                 allow_patterns=sorted(nli_manifest()), token=False)
    verify_locked_snapshot(baseline, "704310ca0bb8eb15bca150fc1e11083cd423dd02", nli_manifest())
    report["baseline"] = score(baseline, cases, "deberta-v2")
    path = snapshot_download(MODEL, revision="08e97d4626c80790e50f75da74ed1fecfda644af",
                             allow_patterns=sorted(_CANDIDATE_MANIFEST), token=False)
    report["candidate_assets"] = verify_locked_snapshot(path, REVISION, _CANDIDATE_MANIFEST)
    report["candidate"] = score(path, cases, "deberta-v2")
    report["candidate_v2_regression"] = score(path, read_cases(V2), "deberta-v2")
    report["complete"] = True
    report["passed"] = report["candidate"]["passed"] and report["candidate_v2_regression"]["passed"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"scope": "authored_v3_and_exposed_v2_not_independently_reviewed",
              "model": MODEL, "revision": REVISION, "complete": False,
              "passed": False, "production_approved": False}
    try:
        run(report)
    finally:
        data = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        args.out.write_text(data, encoding="utf-8")
        print(data)
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
