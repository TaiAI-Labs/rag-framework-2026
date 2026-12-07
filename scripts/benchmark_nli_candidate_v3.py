"""Second alternative NLI model on an authored, exact-disjoint V3 split."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from scripts.benchmark_nli_candidate import score
from src.core.local_model_assets import verify_locked_snapshot, verify_snapshot_manifest
from src.core.nli_evidence_pilot import evaluate
from src.core.nli_model_manifest import nli_manifest

MODEL = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
REVISION = "08e97d4626c80790e50f75da74ed1fecfda644af"
WEIGHT = "7c8e29f1115986d032e92b0fbaa0bdef1062a46f658b08705f237c05014a8541"
FILES = {"added_tokens.json", "config.json", "model.safetensors", "special_tokens_map.json",
         "spm.model", "tokenizer.json", "tokenizer_config.json"}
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
    from huggingface_hub import HfApi, snapshot_download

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
    info = HfApi().model_info(MODEL, revision=REVISION, files_metadata=True, token=False)
    if info.sha != REVISION:
        raise ValueError("Unexpected candidate revision")
    records = {}
    for file in info.siblings:
        if file.rfilename in FILES:
            if file.rfilename in records or type(file.size) is not int or file.size <= 0:
                raise ValueError("Invalid candidate metadata")
            records[file.rfilename] = {"size": file.size,
                "algorithm": "sha256" if file.lfs else "git-blob-sha1",
                "digest": file.lfs.sha256 if file.lfs else file.blob_id}
    if (set(records) != FILES or sum(r["size"] for r in records.values()) > 650_000_000
            or records["model.safetensors"]["digest"] != WEIGHT):
        raise ValueError("Unexpected candidate asset inventory")
    path = snapshot_download(MODEL, revision=REVISION, allow_patterns=sorted(FILES), token=False)
    report["candidate_assets"] = verify_snapshot_manifest(path, REVISION, records, WEIGHT)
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
