"""Run the separately pinned NLI model against authored Vietnamese pairs in CI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import time

from src.core.local_model_assets import verify_locked_snapshot
from src.core.nli_model_manifest import nli_manifest
from src.core.nli_evidence_pilot import LABELS, calibration_margin, evaluate

MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
REVISION = "704310ca0bb8eb15bca150fc1e11083cd423dd02"
FIXTURE = Path("evals/nli_vi_pilot_v1/pairs.jsonl")
CALIBRATION = FIXTURE.with_name("calibration.jsonl")


def run(report, *, localized_audit=False):
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RAG_NLI_PILOT_ISOLATED") != "1":
        raise RuntimeError("Pilot must run in isolated CI")
    import torch
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    data = FIXTURE.read_bytes()
    cases = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    report["fixture_sha256"] = hashlib.sha256(data).hexdigest()
    calibration_data = CALIBRATION.read_bytes()
    calibration = [json.loads(line) for line in calibration_data.decode("utf-8").splitlines() if line.strip()]
    report["calibration_sha256"] = hashlib.sha256(calibration_data).hexdigest()
    start = time.perf_counter()
    manifest = nli_manifest()
    path = snapshot_download(MODEL, revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
                             allow_patterns=sorted(manifest), token=False)
    report["asset_manifest"] = verify_locked_snapshot(path, REVISION, manifest)
    tokenizer = AutoTokenizer.from_pretrained(path, revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
                                               local_files_only=True,
                                               trust_remote_code=False, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        path, revision="704310ca0bb8eb15bca150fc1e11083cd423dd02",
        local_files_only=True, trust_remote_code=False,
        use_safetensors=True, torch_dtype=torch.float32).eval()
    if model.config.model_type != "deberta-v2" or model.config.num_labels != 3:
        raise ValueError("Unexpected model architecture")
    if tuple(model.config.id2label[i].casefold() for i in range(3)) != LABELS:
        raise ValueError("Unexpected NLI labels")
    report["init_seconds"] = time.perf_counter() - start
    predictions, latency = [], []
    with torch.inference_mode():
        for case in cases + calibration:
            start = time.perf_counter()
            inputs = tokenizer(case["premise"], case["hypothesis"], return_tensors="pt", truncation=False)
            if not 1 <= inputs["input_ids"].shape[-1] <= 512:
                raise ValueError("Pair exceeds token bound")
            logits = model(**inputs, return_dict=True).logits
            if tuple(logits.shape) != (1, 3):
                raise ValueError("Unexpected logit shape")
            predictions.append(logits[0].float().tolist())
            latency.append((time.perf_counter() - start) * 1000)
    gate_predictions = predictions[:len(cases)]
    margin = calibration_margin(calibration, predictions[len(cases):], cases)
    report.update(evaluate(cases, gate_predictions))
    report["calibration_cases"] = len(calibration)
    report["calibrated_abstention"] = evaluate(cases, gate_predictions, margin)
    report["latency_p95_ms"] = sorted(latency[:len(cases)])[(95 * len(cases) + 99) // 100 - 1]
    report["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    report["complete"] = True
    if localized_audit:
        from src.core.nli_localized_evidence import compare_localized
        fresh_data = FIXTURE.with_name("localized_fresh.jsonl").read_bytes()
        fresh = [json.loads(line) for line in fresh_data.decode("utf-8").splitlines() if line.strip()]
        if len(fresh) != 18 or len({c["domain"] for c in fresh}) != 6:
            raise ValueError("Incomplete new authored challenge")
        for domain in {c["domain"] for c in fresh}:
            if sorted(c["label"] for c in fresh if c["domain"] == domain) != sorted(LABELS):
                raise ValueError("Incomplete fresh contrastive group")
        for field in ("id", "domain", "premise", "hypothesis"):
            if {c[field] for c in fresh} & {c[field] for c in cases + calibration}:
                raise ValueError("Fresh challenge overlaps previous data")
        charged = pairs = 0

        def score_pair(premise, hypothesis):
            nonlocal charged, pairs
            inputs = tokenizer(premise, hypothesis, return_tensors="pt", truncation=False)
            units = inputs["input_ids"].shape[-1]
            if not 1 <= units <= 512 or charged + units > 65536 or pairs >= 256:
                raise ValueError("Localized audit inference budget exceeded")
            charged += units
            pairs += 1
            with torch.inference_mode():
                logits = model(**inputs, return_dict=True).logits
            if tuple(logits.shape) != (1, 3):
                raise ValueError("Unexpected localized logit shape")
            return logits[0].float().tolist()

        fresh_scores = [score_pair(c["premise"], c["hypothesis"]) for c in fresh]
        old = compare_localized(cases, gate_predictions, score_pair, minimum=10)
        new = compare_localized(fresh, fresh_scores, score_pair, minimum=5)
        report["localized_audit"] = {
            "fresh_fixture_sha256": hashlib.sha256(fresh_data).hexdigest(),
            "known": old, "fresh_authored": new, "additional_pairs": pairs,
            "additional_input_tokens": charged,
            "passed": old["passed"] and new["passed"], "production_approved": False}



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--localized-audit", action="store_true")
    args = parser.parse_args()
    report = {"model": MODEL, "revision": REVISION, "complete": False, "passed": False,
              "scope": "isolated_authored_vi_nli_pairs"}
    try:
        run(report, localized_audit=args.localized_audit)
    finally:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return int(not report["passed"] or (args.localized_audit and not report.get("localized_audit", {}).get("passed", False)))


if __name__ == "__main__":
    raise SystemExit(main())
