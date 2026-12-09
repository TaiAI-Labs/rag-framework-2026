"""Isolated alternative NLI candidate; new authored split, not independent human review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter, monotonic

from src.core.local_model_assets import verify_locked_snapshot, verify_snapshot_manifest
from src.core.nli_evidence_pilot import LABELS, evaluate
from src.core.nli_model_manifest import candidate_manifest, nli_manifest

BASE = Path("evals/nli_vi_pilot_v1")
NEW = Path("evals/nli_vi_candidate_v2/pairs.jsonl")
FILES = ("config.json", "model.safetensors", "sentencepiece.bpe.model",
         "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json")
WEIGHT = "91b323ccf247ec1e3b5925d566230bae7c52de8147e6062b42e250089a3fc80b"


def load_cases():
    cases = [json.loads(line) for line in NEW.read_text(encoding="utf-8").splitlines()]
    old = [json.loads(line) for name in ("pairs.jsonl", "calibration.jsonl")
           for line in (BASE / name).read_text(encoding="utf-8").splitlines() if line.strip()]
    for field in ("id", "domain", "premise", "hypothesis"):
        if {c[field] for c in old} & {c[field] for c in cases}:
            raise ValueError("Candidate evaluation overlaps previous split")
    evaluate(cases, [[0, 0, 0]] * len(cases))
    return cases


def verify_candidate_path(path, architecture):
    """Bind approved snapshot identity and complete inventory before model load."""
    path = Path(path).resolve(strict=True)
    expected = {
        "704310ca0bb8eb15bca150fc1e11083cd423dd02": "deberta-v2",
        "6ebbd640507e968c1e03eec6f56edd2a79388f36": "xlm-roberta",
        "08e97d4626c80790e50f75da74ed1fecfda644af": "deberta-v2",
    }
    if expected.get(path.name) != architecture or path.name not in expected:
        raise ValueError("Unapproved NLI revision or architecture")
    verify_locked_snapshot(path, path.name, candidate_manifest(path.name))
    return path


def _prepare_pairs(tokenizer, pairs, deadline):
    """Preflight every encoded pair before any forward call; never truncate."""
    prepared = []
    for premise, hypothesis in pairs:
        if monotonic() >= deadline:
            raise TimeoutError("NLI scoring deadline exceeded during preflight")
        start = perf_counter()
        inputs = tokenizer(premise, hypothesis, return_tensors="pt", truncation=False)
        if not 1 <= inputs["input_ids"].shape[-1] <= 512:
            raise ValueError("Candidate pair exceeds token bound")
        prepared.append((inputs, (perf_counter() - start) * 1000))
    if monotonic() >= deadline:
        raise TimeoutError("NLI scoring deadline exceeded during preflight")
    return prepared


def _score_prepared(model, prepared, deadline):
    """Cooperative bound, checked before and after every model forward."""
    results, times = [], []
    for inputs, encode_ms in prepared:
        if monotonic() >= deadline:
            raise TimeoutError("NLI scoring deadline exceeded")
        start = perf_counter()
        output = model(**inputs, return_dict=True)
        if monotonic() >= deadline:
            raise TimeoutError("NLI scoring deadline exceeded")
        logits = output.logits
        if tuple(logits.shape) != (1, 3):
            raise ValueError("Unexpected candidate logit shape")
        results.append(logits[0].float().tolist())
        times.append(encode_ms + (perf_counter() - start) * 1000)
    return results, times


def score_pairs(path, pairs, architecture):
    """Score only unlabeled pairs using the existing locked local loader."""
    if len(pairs) != 36 or any(not isinstance(pair, (tuple, list)) or len(pair) != 2
                               or any(not isinstance(value, str) or not value.strip()
                                      for value in pair) for pair in pairs):
        raise ValueError("Exactly 36 unlabeled NLI pairs required")
    path = verify_candidate_path(path, architecture)
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    start = perf_counter()
    if path.name == "704310ca0bb8eb15bca150fc1e11083cd423dd02":
        tokenizer = AutoTokenizer.from_pretrained(
            str(path), revision="704310ca0bb8eb15bca150fc1e11083cd423dd02", local_files_only=True,
            trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            str(path), revision="704310ca0bb8eb15bca150fc1e11083cd423dd02", local_files_only=True,
            trust_remote_code=False, use_safetensors=True, torch_dtype=torch.float32).eval()
    elif path.name == "6ebbd640507e968c1e03eec6f56edd2a79388f36":
        tokenizer = AutoTokenizer.from_pretrained(
            str(path), revision="6ebbd640507e968c1e03eec6f56edd2a79388f36", local_files_only=True,
            trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            str(path), revision="6ebbd640507e968c1e03eec6f56edd2a79388f36", local_files_only=True,
            trust_remote_code=False, use_safetensors=True, torch_dtype=torch.float32).eval()
    elif path.name == "08e97d4626c80790e50f75da74ed1fecfda644af":
        tokenizer = AutoTokenizer.from_pretrained(
            str(path), revision="08e97d4626c80790e50f75da74ed1fecfda644af", local_files_only=True,
            trust_remote_code=False, use_fast=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            str(path), revision="08e97d4626c80790e50f75da74ed1fecfda644af", local_files_only=True,
            trust_remote_code=False, use_safetensors=True, torch_dtype=torch.float32).eval()
    else:
        raise ValueError("Unapproved NLI revision")
    if model.config.model_type != architecture or model.config.num_labels != 3:
        raise ValueError("Unexpected candidate architecture")
    if tuple(model.config.id2label[i].casefold() for i in range(3)) != LABELS:
        raise ValueError("Unexpected candidate label order")
    init = perf_counter() - start
    deadline = monotonic() + 180.0
    prepared = _prepare_pairs(tokenizer, pairs, deadline)
    with torch.inference_mode():
        results, times = _score_prepared(model, prepared, deadline)
    return results, {"init_seconds": init,
                     "latency_p95_ms": sorted(times)[(95 * len(times) + 99) // 100 - 1]}


def score(path, cases, architecture):
    pairs = tuple((case["premise"], case["hypothesis"]) for case in cases)
    results, timing = score_pairs(path, pairs, architecture)
    return {**evaluate(cases, results), **timing}


def run(report):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RAG_NLI_PILOT_ISOLATED") != "1":
        raise RuntimeError("Candidate must run in isolated CI")
    import torch
    from huggingface_hub import HfApi, snapshot_download

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    cases = load_cases()
    report["fixture_sha256"] = hashlib.sha256(NEW.read_bytes()).hexdigest()
    baseline = snapshot_download("MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
                                 revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
                                 allow_patterns=sorted(nli_manifest()), token=False)
    verify_locked_snapshot(baseline, "704310ca0bb8eb15bca150fc1e11083cd423dd02", nli_manifest())
    report["baseline"] = score(baseline, cases, "deberta-v2")
    info = HfApi().model_info("MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli",
                              revision="6ebbd640507e968c1e03eec6f56edd2a79388f36",
                              files_metadata=True, token=False)
    if info.sha != "6ebbd640507e968c1e03eec6f56edd2a79388f36":
        raise ValueError("Candidate revision mismatch")
    records = {}
    for file in info.siblings:
        if file.rfilename in FILES:
            records[file.rfilename] = {"size": file.size,
                "algorithm": "sha256" if file.lfs else "git-blob-sha1",
                "digest": file.lfs.sha256 if file.lfs else file.blob_id}
    if set(records) != set(FILES) or sum(r["size"] for r in records.values()) > 600_000_000:
        raise ValueError("Candidate asset inventory mismatch")
    path = snapshot_download("MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli",
                             revision="6ebbd640507e968c1e03eec6f56edd2a79388f36",
                             allow_patterns=list(FILES), token=False)
    report["candidate_assets"] = verify_snapshot_manifest(
        path, "6ebbd640507e968c1e03eec6f56edd2a79388f36", records, WEIGHT)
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
