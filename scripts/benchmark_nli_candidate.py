"""Isolated alternative NLI candidate; new authored split, not independent human review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

from src.core.local_model_assets import verify_locked_snapshot
from src.core.nli_evidence_pilot import LABELS, evaluate
from src.core.nli_model_manifest import nli_manifest

BASE = Path("evals/nli_vi_pilot_v1")
NEW = Path("evals/nli_vi_candidate_v2/pairs.jsonl")
# Public artifact inventory observed in run 47793166088, job 146540385339.
# This locks reproducibility, not upstream identity or model quality.
_CANDIDATE_MANIFEST = {
    "config.json": {"size": 1032,
                    "sha256": "79862295be1538a947e0f56d495ef8d658c3eaebcfb42c7ad96229d195ca745d"},
    "model.safetensors": {"size": 427997022,
                          "sha256": "91b323ccf247ec1e3b5925d566230bae7c52de8147e6062b42e250089a3fc80b"},
    "sentencepiece.bpe.model": {"size": 5069051,
                                "sha256": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865"},
    "special_tokens_map.json": {"size": 280,
                                "sha256": "06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f"},
    "tokenizer.json": {"size": 17082758,
                        "sha256": "098c131bb4423163db239755e309facaa6850059f850f9f3d88a78344a4b631c"},
    "tokenizer_config.json": {"size": 565,
                              "sha256": "86139ce1f39e814bcdb99a6fe30c0c4983911508aad07417e616d994fb74eb25"},
}


def load_cases():
    cases = [json.loads(line) for line in NEW.read_text(encoding="utf-8").splitlines()]
    old = [json.loads(line) for name in ("pairs.jsonl", "calibration.jsonl")
           for line in (BASE / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    for field in ("id", "domain", "premise", "hypothesis"):
        if {c[field] for c in old} & {c[field] for c in cases}:
            raise ValueError("Candidate evaluation overlaps previous split")
    evaluate(cases, [[0, 0, 0]] * len(cases))
    return cases


def _load_local_model(path, architecture):
    """Only the two verified snapshot revisions; no arbitrary model identifier."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    if architecture == "deberta-v2" and Path(path).name == "704310ca0bb8eb15bca150fc1e11083cd423dd02":
        tokenizer = AutoTokenizer.from_pretrained(
            path, revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
            local_files_only=True, trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            path, revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
            local_files_only=True, trust_remote_code=False, use_safetensors=True,
            torch_dtype=torch.float32).eval()
    elif architecture == "deberta-v2" and Path(path).name == "08e97d4626c80790e50f75da74ed1fecfda644af":
        tokenizer = AutoTokenizer.from_pretrained(
            path, revision="08e97d4626c80790e50f75da74ed1fecfda644af",
            local_files_only=True, trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            path, revision="08e97d4626c80790e50f75da74ed1fecfda644af",
            local_files_only=True, trust_remote_code=False, use_safetensors=True,
            torch_dtype=torch.float32).eval()
    elif architecture == "xlm-roberta" and Path(path).name == "6ebbd640507e968c1e03eec6f56edd2a79388f36":
        tokenizer = AutoTokenizer.from_pretrained(
            path, revision="6ebbd640507e968c1e03eec6f56edd2a79388f36",
            local_files_only=True, trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            path, revision="6ebbd640507e968c1e03eec6f56edd2a79388f36",
            local_files_only=True, trust_remote_code=False, use_safetensors=True,
            torch_dtype=torch.float32).eval()
    else:
        raise ValueError("Unexpected local NLI snapshot revision or architecture")
    return tokenizer, model


def score(path, cases, architecture):
    import torch

    start = perf_counter()
    tokenizer, model = _load_local_model(path, architecture)
    if model.config.model_type != architecture or model.config.num_labels != 3:
        raise ValueError("Unexpected candidate architecture")
    if tuple(model.config.id2label[i].casefold() for i in range(3)) != LABELS:
        raise ValueError("Unexpected candidate label order")
    init = perf_counter() - start
    results, times = [], []
    with torch.inference_mode():
        for case in cases:
            start = perf_counter()
            inputs = tokenizer(case["premise"], case["hypothesis"], return_tensors="pt",
                               truncation=False)
            if not 1 <= inputs["input_ids"].shape[-1] <= 512:
                raise ValueError("Candidate pair exceeds token bound")
            logits = model(**inputs, return_dict=True).logits
            if tuple(logits.shape) != (1, 3):
                raise ValueError("Unexpected candidate logit shape")
            results.append(logits[0].float().tolist())
            times.append((perf_counter() - start) * 1000)
    return {**evaluate(cases, results), "init_seconds": init,
            "latency_p95_ms": sorted(times)[(95 * len(times) + 99) // 100 - 1]}


def run(report):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RAG_NLI_PILOT_ISOLATED") != "1":
        raise RuntimeError("Candidate must run in isolated CI")
    import torch
    from huggingface_hub import snapshot_download

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cases = load_cases()
    report["fixture_sha256"] = hashlib.sha256(NEW.read_bytes()).hexdigest()
    baseline = snapshot_download("MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
                                 revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
                                 allow_patterns=sorted(nli_manifest()), token=False)
    verify_locked_snapshot(baseline, "704310ca0bb8eb15bca150fc1e11083cd423dd02", nli_manifest())
    report["baseline"] = score(baseline, cases, "deberta-v2")
    path = snapshot_download("MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli",
                             revision="6ebbd640507e968c1e03eec6f56edd2a79388f36",
                             allow_patterns=sorted(_CANDIDATE_MANIFEST), token=False)
    report["candidate_assets"] = verify_locked_snapshot(
        path, "6ebbd640507e968c1e03eec6f56edd2a79388f36", _CANDIDATE_MANIFEST)
    report["candidate"] = score(path, cases, "xlm-roberta")
    report["complete"] = True
    report["passed"] = report["candidate"]["passed"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"scope": "new_authored_vi_split_not_independently_reviewed",
              "complete": False, "passed": False, "production_approved": False}
    try:
        run(report)
    finally:
        data = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        args.out.write_text(data, encoding="utf-8")
        print(data)
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
