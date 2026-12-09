"""Isolated alternative QA reader screen, not a production adapter.

Both readers use the same existing development pairs and unchanged margin/gap
calibration policy. The old packed pilot evaluation is regression-only.
"""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import time

from scripts.benchmark_retrieval_load import require_ci
from scripts.router_packed_reader_pilot import load_groups
from src.core.answerability_evidence_adapter import QAReader, calibrate_reader, select_reader
from src.core.local_model_assets import verify_locked_snapshot
from src.core.pinned_model_manifests import pinned_manifest

MODEL = "timpal0l/mdeberta-v3-base-squad2"
REVISION = "34b16f2566a11f2ee413dd4b1ca10e2030ef40fa"
WEIGHT = "16675f4d0b1dcaa8ae44b9d8cd395c7c539de1d5ae06a7242389b195502ef3c2"
FILES = ("added_tokens.json", "config.json", "model.safetensors",
         "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json")
ASSET_LOCK = {
    "added_tokens.json": {
        "size": 23,
        "sha256": "fb697283833d25e2c711f1bc37730ecd8b20f4bd5f015db1d84aefe0adc9155a"
    },
    "config.json": {
        "size": 879,
        "sha256": "37a58cdb26f26ee9ec2ecd037159669c0aec28a015395c91f99736d5498174ee"
    },
    "model.safetensors": {
        "size": 1112909866,
        "sha256": "16675f4d0b1dcaa8ae44b9d8cd395c7c539de1d5ae06a7242389b195502ef3c2"
    },
    "special_tokens_map.json": {
        "size": 173,
        "sha256": "311de3f4eed9d76a43bf0d71f10e62e086ca65ccce9f15d5da0d2098bf519ecc"
    },
    "tokenizer.json": {
        "size": 16316053,
        "sha256": "c6b52ff7043b8e7c0712d94ffa3c8a9c9522538157a11f5b59dd9051105497b7"
    },
    "tokenizer_config.json": {
        "size": 453,
        "sha256": "2bd085c40afa18e83c287df793b3a294ab3e6d5b27521aaed86b86658989aa5c"
    }
}
DEV = Path("evals/evidence_calibration/rewrite-dev.jsonl")
FRESH = Path("evals/evidence_calibration/qa-reader-candidate-v1.jsonl")


def load_evaluation(path=FRESH):
    old, old_digest = load_groups()
    regression = [r for r in old if r["split"] == "evaluation"]
    raw = path.read_bytes()
    fresh = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if len(fresh) != 16 or len({r["id"] for r in fresh}) != 16:
        raise ValueError("Invalid new QA coverage")
    domains = {}
    for row in fresh:
        if (set(row) != {"id", "domain", "question", "sentences", "expected"}
                or any(not isinstance(row[k], str) or not row[k].strip()
                       or len(row[k]) > 512 for k in ("id", "domain", "question"))
                or not isinstance(row["sentences"], list) or len(row["sentences"]) != 3
                or any(not isinstance(s, str) or not s.strip() or len(s) > 512
                       for s in row["sentences"]) or len(set(row["sentences"])) != 3
                or (row["expected"] is not None and
                    (type(row["expected"]) is not int or not 0 <= row["expected"] < 3))):
            raise ValueError("Invalid candidate evaluation row")
        domains.setdefault(row["domain"], []).append(row)
    if (len(domains) != 8 or any(len(g) != 2 or sum(r["expected"] is None for r in g) != 1
                                or g[0]["sentences"] != g[1]["sentences"] for g in domains.values())):
        raise ValueError("Incomplete positive/null domain pairs")
    for field in ("id", "domain", "question"):
        if {r[field] for r in old} & {r[field] for r in fresh}:
            raise ValueError("Evaluation overlaps prior packed groups")
    if {s for r in old for s in r["sentences"]} & {s for r in fresh for s in r["sentences"]}:
        raise ValueError("Evaluation reuses prior sentences")
    return {"regression": regression, "fresh": fresh}, {
        "regression_sha256": old_digest, "fresh_sha256": hashlib.sha256(raw).hexdigest()}


def candidate_records(info):
    if info.sha != REVISION:
        raise ValueError("Unexpected candidate revision")
    records = {f.rfilename: {"size": f.size, "algorithm": "sha256" if f.lfs else "git-blob-sha1",
                             "digest": f.lfs.sha256 if f.lfs else f.blob_id}
               for f in info.siblings if f.rfilename in FILES}
    if (set(records) != set(FILES)
            or any(type(r["size"]) is not int or r["size"] <= 0 for r in records.values())
            or sum(r["size"] for r in records.values()) > 1_200_000_000
            or records["model.safetensors"]["algorithm"] != "sha256"
            or records["model.safetensors"]["digest"] != WEIGHT):
        raise ValueError("Invalid candidate asset inventory")
    return records


class CandidateReader(QAReader):
    def __init__(self, path, records, development):
        if records is not None and set(records) != set(ASSET_LOCK):
            raise ValueError("Unexpected candidate provisioning inventory")
        self.asset_manifest = verify_locked_snapshot(path, REVISION, ASSET_LOCK)
        import torch
        from transformers import AutoModelForQuestionAnswering, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(
            str(path), revision="34b16f2566a11f2ee413dd4b1ca10e2030ef40fa",
            local_files_only=True, trust_remote_code=False, use_fast=True)
        self.model = AutoModelForQuestionAnswering.from_pretrained(
            str(path), revision="34b16f2566a11f2ee413dd4b1ca10e2030ef40fa",
            local_files_only=True, trust_remote_code=False, use_safetensors=True,
            torch_dtype=torch.float32).eval()
        if (self.model.config.model_type != "deberta-v2" or self.model.config.num_labels != 2
                or not self.tokenizer.is_fast or self.tokenizer.cls_token_id is None):
            raise ValueError("Unexpected candidate QA architecture")
        items, _ = self.prepare([(r["query"], r["sentence"]) for r in development])
        spans = self.score(items, time.monotonic_ns() + 180_000_000_000)
        self.threshold, self.calibration = calibrate_reader(development, spans)


def evaluate_reader(reader, datasets):
    start = time.monotonic_ns()
    deadline = start + 180_000_000_000
    result = {"threshold": reader.threshold, "splits": {}, "encoded_pairs": 0, "input_tokens": 0}
    for split, rows in datasets.items():
        scored = []
        for row in rows:
            items, units = reader.prepare([(row["question"], sentence) for sentence in row["sentences"]])
            spans = reader.score(items, deadline)
            if len(spans) != 3 or any(s.text not in sentence for s, sentence in zip(
                    spans, row["sentences"], strict=True)):
                raise ValueError("Invalid candidate evidence span")
            selected = select_reader(dict(enumerate(spans)), reader.threshold)
            scored.append({"id": row["id"], "expected": row["expected"],
                           "selected": selected[0] if selected else None,
                           "margins": [s.margin for s in spans]})
            result["encoded_pairs"] += len(spans)
            result["input_tokens"] += units
        result["splits"][split] = {
            "answerable_correct": sum(r["expected"] is not None and r["selected"] == r["expected"]
                                      for r in scored),
            "negative_correct": sum(r["expected"] is None and r["selected"] is None for r in scored),
            "wrong_accepted": sum(r["selected"] is not None and r["selected"] != r["expected"]
                                  for r in scored), "rows": scored}
    result["elapsed_ms"] = (time.monotonic_ns() - start) / 1_000_000
    return result


def screen(baseline, candidate):
    old, new = baseline["splits"], candidate["splits"]
    return (baseline["encoded_pairs"] == candidate["encoded_pairs"] == 72
            and new["fresh"]["answerable_correct"] >= 6
            and new["fresh"]["negative_correct"] == 8
            and new["fresh"]["wrong_accepted"] == new["regression"]["wrong_accepted"] == 0
            and new["regression"]["negative_correct"] == 4
            and new["regression"]["answerable_correct"] >= old["regression"]["answerable_correct"]
            and (new["fresh"]["answerable_correct"] > old["fresh"]["answerable_correct"]
                 or (new["fresh"]["answerable_correct"] >= old["fresh"]["answerable_correct"]
                     and new["fresh"]["wrong_accepted"] < old["fresh"]["wrong_accepted"])))


def run(report):
    require_ci()
    import torch
    from huggingface_hub import HfApi, snapshot_download

    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    datasets, digests = load_evaluation()
    report.update(digests)
    dev_bytes = DEV.read_bytes()
    report["development_sha256"] = hashlib.sha256(dev_bytes).hexdigest()
    development = [json.loads(line) for line in dev_bytes.decode("utf-8").splitlines() if line.strip()]
    if len(development) != 12:
        raise ValueError("Unexpected reader development coverage")
    dev_questions = {r["query"] for r in development}
    dev_sentences = {r["sentence"] for r in development}
    if any(r["question"] in dev_questions or set(r["sentences"]) & dev_sentences
           for rows in datasets.values() for r in rows):
        raise ValueError("Evaluation overlaps calibration")
    base = snapshot_download("deepset/xlm-roberta-base-squad2",
                             revision="a5fab9908c8d856e8c583fd41ba6d92444e46477",
                             allow_patterns=sorted(pinned_manifest("reader")), token=False)
    reader = QAReader(base, development)
    report["baseline"] = evaluate_reader(reader, datasets)
    del reader
    gc.collect()
    info = HfApi().model_info(MODEL, revision="34b16f2566a11f2ee413dd4b1ca10e2030ef40fa",
                              files_metadata=True, token=False)
    records = candidate_records(info)
    path = snapshot_download(MODEL, revision="34b16f2566a11f2ee413dd4b1ca10e2030ef40fa",
                             allow_patterns=list(FILES), token=False)
    reader = CandidateReader(path, records, development)
    report["candidate_assets"] = reader.asset_manifest
    report["candidate"] = evaluate_reader(reader, datasets)
    report["complete"] = report["baseline"]["encoded_pairs"] == report["candidate"]["encoded_pairs"] == 72
    report["candidate_screen_passed"] = screen(report["baseline"], report["candidate"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"scope": "authored_qa_candidate_screen", "candidate_model": MODEL,
              "candidate_revision": REVISION, "complete": False, "candidate_screen_passed": False,
              "semantic_verified": False, "production_approved": False}
    try:
        run(report)
    finally:
        data = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        args.out.write_text(data, encoding="utf-8")
        print(data)
    # Quality verdict is separate; the existing router acceptance remains required.
    return int(not report["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
