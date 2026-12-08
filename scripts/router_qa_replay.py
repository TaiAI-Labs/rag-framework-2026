"""Offline counterfactual QA replacement on authored, scope-checked CI shards.

No gold labels enter the reader. Same semantic selection and consensus.
Not a runtime dispatch, latency SLA, or production approval.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import time

from scripts.aggregate_router_llm import aggregate
from scripts.benchmark_router_llm import load_cases, normalize
from scripts.router_qa_candidate import ASSET_LOCK, CandidateReader, DEV, MODEL, REVISION
from src.core.answerability_evidence_adapter import consensus, requires_reader, select_reader
from src.core.semantic_evidence_adapter import MAX_CANDIDATES

DATASETS = ("regression", "holdout", "attribute")


def validate_choices(row, case, corpus):
    choices = row["qa_replay"]
    diagnostic = row["semantic"]
    if (not isinstance(choices, list) or not 1 <= len(choices) <= MAX_CANDIDATES
            or not diagnostic or diagnostic.get("completed") is not True
            or row.get("scope_ok") is not True or row.get("candidates", {}).get("scope_ok") is not True):
        raise ValueError("Incomplete or unsafe replay evidence")
    indexed = {}
    for item in choices:
        if (not isinstance(item, dict) or set(item) != {"id", "source", "text"}
                or not isinstance(item["id"], str) or not re.fullmatch(r"S[1-9]\d*\.[1-9]\d*", item["id"])
                or item["id"] in indexed or item["source"] not in corpus
                or not isinstance(item["text"], str) or not item["text"].strip()
                or len(item["text"]) > 4096 or item["text"] not in corpus[item["source"]]):
            raise ValueError("Invalid literal replay evidence")
        indexed[item["id"]] = item
    if (set(indexed) != set(diagnostic["semantic_scores"])
            or set(indexed) != set(diagnostic["qa_margins"])
            or len(diagnostic["semantic_selected"]) > 1
            or not set(diagnostic["semantic_selected"]) <= set(indexed)
            or not requires_reader(case["question"])):
        raise ValueError("Replay score or selection mismatch")
    return indexed


def replay_case(reader, row, case, corpus, deadline):
    indexed = validate_choices(row, case, corpus)
    # No case gold fields are passed to prepare/score.
    items, units = reader.prepare([(case["question"], item["text"]) for item in indexed.values()])
    spans = reader.score(items, deadline)
    if len(spans) != len(indexed) or any(not span.text.strip() or span.text not in item["text"]
                                       for span, item in zip(spans, indexed.values(), strict=True)):
        raise ValueError("Invalid replay QA span")
    reader_ids = select_reader(dict(zip(indexed, spans, strict=True)), reader.threshold)
    selected = consensus(tuple(row["semantic"]["semantic_selected"]), reader_ids)
    negative = case["tags"][0] == "negative"
    chosen = indexed[selected[0]] if selected else None
    correct = (chosen is None if negative else chosen is not None
               and {chosen["source"]} == set(case["sources"])
               and all(normalize(fragment) in normalize(chosen["text"]) for fragment in case["evidence"]))
    return {"id": case["id"], "route": case["tags"][0], "baseline_correct": row["correct"],
            "correct": correct, "answered": chosen is not None, "selected": list(selected),
            "reader_selected": list(reader_ids), "pairs": len(indexed), "input_tokens": units,
            "replayed": True}


def summarize(rows):
    positive = [r for r in rows if r["route"] != "negative"]
    negative = [r for r in rows if r["route"] == "negative"]
    balanced = [r for r in positive if r["route"] == "balanced"]
    return {"answerable_correct": sum(r["correct"] for r in positive),
            "balanced_correct": sum(r["correct"] for r in balanced),
            "negative_correct": sum(r["correct"] and not r["answered"] for r in negative),
            "wrong_accepted": sum(r["answered"] and not r["correct"] for r in rows),
            "recovered": sum(r["correct"] and not r["baseline_correct"] for r in positive),
            "regressed": sum(r["baseline_correct"] and not r["correct"] for r in rows),
            "replayed": sum(r["replayed"] for r in rows),
            "encoded_pairs": sum(r["pairs"] for r in rows),
            "input_tokens": sum(r["input_tokens"] for r in rows)}


def replay_reports(reader, reports):
    if len(reports) != 12 or {(r["dataset"], r["shard"]) for r in reports} != {
            (dataset, shard) for dataset in DATASETS for shard in range(4)}:
        raise ValueError("Incomplete 12-shard replay")
    output = {}
    deadline = time.monotonic_ns() + 300_000_000_000
    all_rows = []
    for dataset in DATASETS:
        base = aggregate([r for r in reports if r["dataset"] == dataset], dataset)
        if base["errors"]:
            raise ValueError("Original shard integrity checks failed")
        cases, paths = load_cases(dataset)
        corpus = {p.stem: p.read_text(encoding="utf-8") for p in paths}
        by_id = {r["id"]: r for r in base["rows"]}
        rows = []
        for case in cases:
            row = by_id[case["id"]]
            if requires_reader(case["question"]):
                rows.append(replay_case(reader, row, case, corpus, deadline))
            else:
                if row.get("qa_replay") is not None:
                    raise ValueError("Unexpected non-reader replay")
                rows.append({"id": case["id"], "route": case["tags"][0],
                             "baseline_correct": row["correct"], "correct": row["correct"],
                             "answered": row["status"] == "success", "replayed": False,
                             "pairs": 0, "input_tokens": 0})
        metrics = summarize(rows)
        floor, balanced_floor, negative_floor = (26, 6, 4) if dataset == "regression" else (13, 3, 8)
        metrics["would_meet_quality_floors"] = (
            metrics["answerable_correct"] >= floor and metrics["balanced_correct"] >= balanced_floor
            and metrics["negative_correct"] == negative_floor and metrics["wrong_accepted"] == 0
            and metrics["regressed"] == 0
            and all(sum(r["correct"] for r in rows if r["route"] == route) >= balanced_floor
                    for route in ("short", "lexical", "broad"))
            and all(r["attempts"] == 1 and r["scope_ok"] for r in base["rows"]))
        output[dataset] = {"metrics": metrics, "rows": rows}
        all_rows.extend(rows)
    return {"datasets": output, "totals": summarize(all_rows), "complete": len(all_rows) == 84,
            "all_quality_floors_met": all(r["metrics"]["would_meet_quality_floors"]
                                         for r in output.values())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RAG_QA_REPLAY_ISOLATED") != "1" or os.environ.get("QDRANT_API_KEY")):
        raise RuntimeError("Authored replay requires isolated CI")
    import torch
    from huggingface_hub import snapshot_download

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    report = {"scope": "authored_router_qa_counterfactual", "model": MODEL, "revision": REVISION,
              "complete": False, "production_approved": False, "runtime_budget_verified": False}
    try:
        paths = sorted(args.input.rglob("router-llm-shard-*.json"))
        if len(paths) != 12 or any(p.stat().st_size > 2_000_000 for p in paths):
            raise ValueError("Invalid replay artifact coverage or size")
        reports = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
        raw = DEV.read_bytes()
        development = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
        if len(development) != 12:
            raise ValueError("Invalid calibration coverage")
        report["development_sha256"] = hashlib.sha256(raw).hexdigest()
        path = snapshot_download(MODEL, revision="34b16f2566a11f2ee413dd4b1ca10e2030ef40fa",
                                 allow_patterns=sorted(ASSET_LOCK), token=False)
        reader = CandidateReader(path, None, development)
        report["asset_manifest"] = reader.asset_manifest
        report["threshold"] = reader.threshold
        report.update(replay_reports(reader, reports))
    finally:
        raw = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        args.out.write_text(raw, encoding="utf-8")
        print(raw)
    return int(not report["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
