"""Locked CPU pair scoring isolated from unaccepted routing and generation."""
import math
import threading
import time
from types import MappingProxyType

from src.core.local_model_assets import verified_local_assets, verify_locked_snapshot
from src.core.pinned_model_manifests import pinned_manifest

MODEL = "BAAI/bge-reranker-v2-m3"
REVISION = "4fbe71308d6800b0dc717b8c148c8d399deb909d"
DECODER = "calibrated_cross_encoder_v1"
EXPERIMENTAL_DECODER = "calibrated_cross_encoder_v2"
PROFILE = "local-reranker"
MAX_AGGREGATE_TOKENS = 16384
MAX_PAIR_TOKENS = 512
MAX_CANDIDATES = 26
MAX_BATCH = 4
ROUTES = ("short", "lexical", "balanced", "compare")


def calibrate(rows, scores):
    """Use a conservative negative ceiling plus fixed margin per query type.

    A development set is intentionally separate from the benchmark corpus.
    Report development recall; do not optimize on acceptance cases.
    """
    if len(rows) != len(scores) or any(not math.isfinite(s) for s in scores):
        raise ValueError("Invalid calibration scores")
    thresholds, metrics = {}, {}
    for route in ROUTES:
        positive = [s for row, s in zip(rows, scores) if row["route"] == route and row["relevant"] is True]
        negative = [s for row, s in zip(rows, scores) if row["route"] == route and row["relevant"] is False]
        if len(positive) < 2 or len(negative) < 2:
            raise ValueError("Insufficient independent development examples")
        threshold = max(negative) + 0.25
        thresholds[route] = threshold
        metrics[route] = {"threshold": threshold, "positive_scores": positive,
                          "negative_scores": negative, "dev_recall": sum(s >= threshold for s in positive) / len(positive)}
    return thresholds, metrics


def load_book_tokenizer(model_dir):
    """Check the entire pinned snapshot and open only the local tokenizer."""
    path = verified_local_assets(model_dir)
    if path.name != REVISION:
        raise ValueError("Expected pinned reranker snapshot directory")
    manifest = verify_locked_snapshot(path, REVISION, pinned_manifest("reranker"))
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(
        str(path), revision="4fbe71308d6800b0dc717b8c148c8d399deb909d",
        local_files_only=True, trust_remote_code=False)
    return path, manifest, tokenizer


def encode_book_pairs(tokenizer, pairs):
    """Encode without truncation for preflight and CPU inference."""
    if not 1 <= len(pairs) <= MAX_CANDIDATES * 2:
        raise ValueError("Invalid pair count")
    encoded, total = [], 0
    for query, sentence in pairs:
        item = tokenizer(query, sentence, truncation=False, add_special_tokens=True)
        count = len(item["input_ids"])
        if not 1 <= count <= MAX_PAIR_TOKENS:
            raise ValueError("Pair exceeds token limit")
        encoded.append(item)
        total += count
    if total + len(pairs) > MAX_AGGREGATE_TOKENS:
        raise ValueError("Aggregate pair budget exceeded")
    return encoded, total


class _BookPairScorer:
    def __init__(self, model_dir, profile_id, calibration_rows):
        import torch
        from transformers import AutoModelForSequenceClassification

        path, self.asset_manifest, self.tokenizer = load_book_tokenizer(model_dir)
        self.profile_id = profile_id
        self.model = AutoModelForSequenceClassification.from_pretrained(
            str(path), revision="4fbe71308d6800b0dc717b8c148c8d399deb909d",
            local_files_only=True, trust_remote_code=False, use_safetensors=True,
            torch_dtype=torch.float32).eval()
        if self.model.config.num_labels != 1:
            raise ValueError("Expected single relevance logit")
        self._lock = threading.Lock()
        self.last_diagnostics = None
        pairs = [(row["query"], row["sentence"]) for row in calibration_rows]
        encoded, _ = self._encode_pairs(pairs)
        scores = self._score(encoded, time.monotonic_ns() + 180_000_000_000)
        thresholds, self.calibration = calibrate(calibration_rows, scores)
        self._thresholds = MappingProxyType(thresholds)

    def _encode_pairs(self, pairs):
        return encode_book_pairs(self.tokenizer, pairs)

    def _score(self, encoded, deadline, progress=None):
        import torch

        values = []
        with torch.inference_mode():
            for i in range(0, len(encoded), MAX_BATCH):
                if time.monotonic_ns() >= deadline:
                    raise TimeoutError()
                batch = self.tokenizer.pad(encoded[i:i + MAX_BATCH], padding=True, return_tensors="pt")
                logits = self.model(**batch, return_dict=True).logits
                if logits.ndim != 2 or logits.shape != (len(encoded[i:i + MAX_BATCH]), 1):
                    raise ValueError("Unexpected classifier output")
                scores = logits[:, 0].float().tolist()
                if any(not math.isfinite(s) for s in scores):
                    raise ValueError("Invalid relevance logit")
                values.extend(scores)
                if progress is not None:
                    progress(len(values))
        if time.monotonic_ns() >= deadline:
            raise TimeoutError()
        return values


class BookSemanticScorer:
    def __init__(self, model_dir, calibration_rows):
        self.adapter = _BookPairScorer(model_dir, "book-semantic", calibration_rows)

    def __call__(self, pairs, remaining_tokens, deadline_ns):
        # Reuse exact asset lock, 512 token pair cap, CPU FP32 and batch limits.
        # Charge encoded pair tokens before dispatch; no threshold or retry.
        if not self.adapter._lock.acquire(blocking=False):
            raise RuntimeError("Book semantic scorer busy")
        try:
            encoded, tokens = self.adapter._encode_pairs(pairs)
            if tokens > remaining_tokens:
                raise ValueError("Book semantic token budget exceeded")
            return self.adapter._score(encoded, deadline_ns), tokens
        finally:
            self.adapter._lock.release()
