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
from src.core.nli_clause_diagnostic import compare_views, plan_clause_views
from src.core.nli_reverse_diagnostic import compare_reverse_views
from src.core.nli_relevance_diagnostic import compare_relevance_views

MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
REVISION = "704310ca0bb8eb15bca150fc1e11083cd423dd02"
FIXTURE = Path("evals/nli_vi_pilot_v1/pairs.jsonl")
CALIBRATION = FIXTURE.with_name("calibration.jsonl")


def run(report):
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
    clause_plan, expected_extra = plan_clause_views(cases)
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
    # Same loaded, locked model. No extra download, no changes to baseline.
    # Evaluate literal views only on the frozen authored evaluation split.
    clause_scores = []
    extra_count = extra_tokens = 0
    diagnostic_start = time.monotonic()
    try:
        with torch.inference_mode():
            for case, clauses in zip(cases, clause_plan, strict=True):
                local = []
                if len(clauses) > 1:
                    for clause in clauses:
                        if time.monotonic() - diagnostic_start >= 120:
                            raise TimeoutError("Clause diagnostic deadline exceeded")
                        inputs = tokenizer(clause, case["hypothesis"], return_tensors="pt",
                                           truncation=False)
                        tokens = inputs["input_ids"].shape[-1]
                        if (not 1 <= tokens <= 512 or extra_tokens + tokens > 65536
                                or extra_count >= expected_extra):
                            raise ValueError("Clause diagnostic inference budget exceeded")
                        extra_tokens += tokens
                        extra_count += 1
                        logits = model(**inputs, return_dict=True).logits
                        if tuple(logits.shape) != (1, 3):
                            raise ValueError("Unexpected clause logit shape")
                        local.append(logits[0].float().tolist())
                        if time.monotonic() - diagnostic_start >= 120:
                            raise TimeoutError("Clause diagnostic deadline exceeded")
                clause_scores.append(local)
        if extra_count != expected_extra:
            raise ValueError("Incomplete clause scoring")
        report["clause_diagnostic"] = compare_views(cases, gate_predictions, clause_scores)
    except (ValueError, TimeoutError) as exc:
        report["clause_diagnostic"] = {"complete": False, "error_type": type(exc).__name__,
                                       "production_approved": False}
    report["clause_diagnostic"].update(dispatched_pairs=extra_count, input_tokens=extra_tokens,
                                       elapsed_ms=(time.monotonic()-diagnostic_start)*1000)
    if report["clause_diagnostic"]["complete"]:
        report["relevance_diagnostic"] = compare_relevance_views(
            cases, gate_predictions, clause_scores)
    else:
        report["relevance_diagnostic"] = {"complete": False, "production_approved": False}
    reverse_scores = []
    reverse_tokens = 0
    reverse_start = time.monotonic()
    try:
        with torch.inference_mode():
            for case in cases:
                if time.monotonic() - reverse_start >= 120:
                    raise TimeoutError("Reverse diagnostic deadline exceeded")
                inputs = tokenizer(case["hypothesis"], case["premise"], return_tensors="pt",
                                   truncation=False)
                tokens = inputs["input_ids"].shape[-1]
                if not 1 <= tokens <= 512 or reverse_tokens + tokens > 18432:
                    raise ValueError("Reverse diagnostic token budget exceeded")
                reverse_tokens += tokens
                logits = model(**inputs, return_dict=True).logits
                if tuple(logits.shape) != (1, 3):
                    raise ValueError("Unexpected reverse logit shape")
                reverse_scores.append(logits[0].float().tolist())
                if time.monotonic() - reverse_start >= 120:
                    raise TimeoutError("Reverse diagnostic deadline exceeded")
        report["reverse_diagnostic"] = compare_reverse_views(cases, gate_predictions, reverse_scores)
        report["reverse_diagnostic"]["complete"] = True
    except (ValueError, TimeoutError) as exc:
        report["reverse_diagnostic"] = {"complete": False, "error_type": type(exc).__name__,
                                        "production_approved": False}
    report["reverse_diagnostic"].update(scored_pairs=len(reverse_scores), input_tokens=reverse_tokens,
                                        elapsed_ms=(time.monotonic()-reverse_start)*1000)
    report["peak_rss_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    report["complete"] = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"model": MODEL, "revision": REVISION, "complete": False, "passed": False,
              "scope": "isolated_authored_vi_nli_pairs"}
    try:
        run(report)
    finally:
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
