"""Bounded grouped-context QA pilot; authored data only, no production routing.

Compare the same pinned reader scoring sentences independently or a packed
context in forward/reverse order. Calibrate only on the development domains.
"""
import hashlib
import json
import math
from pathlib import Path
import time

from src.core.answerability_evidence_adapter import select_reader

FIXTURE = Path("evals/evidence_calibration/packed-reader-v1.jsonl")


def load_groups(path=FIXTURE):
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    if len(rows) != 16 or len({r["id"] for r in rows}) != 16:
        raise ValueError("Invalid packed reader fixture coverage")
    domains = {}
    for row in rows:
        if (set(row) != {"id", "split", "domain", "question", "sentences", "expected"}
                or row["split"] not in ("development", "evaluation")
                or not isinstance(row["question"], str) or not row["question"].strip()
                or not isinstance(row["sentences"], list) or len(row["sentences"]) != 3
                or any(not isinstance(s, str) or not s.strip() or "\n" in s
                       or len(s) > 512 for s in row["sentences"])
                or len(set(row["sentences"])) != 3
                or (row["expected"] is not None and
                    (type(row["expected"]) is not int or not 0 <= row["expected"] < 3))):
            raise ValueError("Invalid packed reader group")
        domains.setdefault(row["domain"], []).append(row)
    if (len(domains) != 8 or any(len(group) != 2 or len({r["split"] for r in group}) != 1
                               or sum(r["expected"] is None for r in group) != 1
                               for group in domains.values())
            or sum(r["split"] == "development" for r in rows) != 8):
        raise ValueError("Packed reader domain leakage or incomplete split")
    return rows, hashlib.sha256(raw).hexdigest()


def pack(sentences, order):
    if sorted(order) != list(range(len(sentences))) or not sentences:
        raise ValueError("Invalid context order")
    context, ranges = "", []
    for i in order:
        if context:
            context += "\n\n"
        start = len(context)
        context += sentences[i]
        ranges.append((start, len(context), i))
    return context, ranges


def map_span(context, ranges, text):
    """Map only unique exact occurrences entirely within one source sentence."""
    if not isinstance(text, str) or not text.strip():
        return None
    start = context.find(text)
    if start < 0 or context.find(text, start + 1) >= 0:
        return None
    end = start + len(text)
    matches = [i for a, b, i in ranges if a <= start and end <= b]
    return matches[0] if len(matches) == 1 else None


def packed_candidate(sentences, spans):
    if len(spans) != 2 or any(not math.isfinite(s.margin) for s in spans):
        raise ValueError("Invalid packed reader scores")
    ids = []
    for order, span in zip((list(range(len(sentences))), list(reversed(range(len(sentences))))),
                           spans, strict=True):
        context, ranges = pack(sentences, order)
        ids.append(map_span(context, ranges, span.text))
    return {"index": ids[0] if ids[0] is not None and ids[0] == ids[1] else None,
            "margin": min(s.margin for s in spans), "order_ids": ids}


def calibrate_packed(rows):
    if len(rows) != 8 or sum(r["expected"] is None for r in rows) != 4:
        raise ValueError("Invalid packed calibration coverage")
    wrong = [r["packed"]["margin"] for r in rows if r["packed"]["index"] is not None
             and r["packed"]["index"] != r["expected"]]
    return max(0.0, max(wrong) + 0.25) if wrong else 0.0


def metrics(rows, threshold, mode):
    correct = abstention = wrong = 0
    for row in rows:
        selected = row["pairwise"] if mode == "pairwise" else (
            row["packed"]["index"] if row["packed"]["margin"] >= threshold else None)
        expected = row["expected"]
        correct += expected is not None and selected == expected
        abstention += expected is None and selected is None
        wrong += selected is not None and selected != expected
    return {"answerable_correct": correct, "negative_correct": abstention, "wrong_accepted": wrong}


def run_packed_reader(reader):
    rows, digest = load_groups()
    scored = []
    start = time.monotonic_ns()
    deadline = start + 180_000_000_000
    token_total = pairs = 0
    for row in rows:
        question, sentences = row["question"], row["sentences"]
        contexts = [pack(sentences, order)[0] for order in ([0, 1, 2], [2, 1, 0])]
        items, units = reader.prepare([(question, text) for text in sentences + contexts])
        spans = reader.score(items, deadline)
        if len(spans) != 5:
            raise ValueError("Incomplete packed reader inference")
        selected = select_reader(dict(zip(range(3), spans[:3])), reader.threshold)
        scored.append({"id": row["id"], "split": row["split"], "expected": row["expected"],
                       "pairwise": selected[0] if selected else None,
                       "packed": packed_candidate(sentences, spans[3:])})
        token_total += units
        pairs += len(spans)
    development = [r for r in scored if r["split"] == "development"]
    evaluation = [r for r in scored if r["split"] == "evaluation"]
    threshold = calibrate_packed(development)
    baseline = metrics(evaluation, reader.threshold, "pairwise")
    candidate = metrics(evaluation, threshold, "packed")
    return {"scope": "authored_packed_reader_pilot", "fixture_sha256": digest,
            "complete": len(scored) == 16 and pairs == 80,
            "development": metrics(development, threshold, "packed"),
            "evaluation_pairwise": baseline, "evaluation_packed": candidate,
            "threshold": threshold, "pairwise_threshold": reader.threshold,
            "candidate_screen_passed": (candidate["wrong_accepted"] == 0
                and candidate["negative_correct"] == 4 and candidate["answerable_correct"] >= 3
                and candidate["answerable_correct"] > baseline["answerable_correct"]),
            "rows": scored, "encoded_pairs": pairs, "input_tokens": token_total,
            "elapsed_ms": (time.monotonic_ns() - start) / 1_000_000,
            "semantic_verified": False, "production_approved": False}
