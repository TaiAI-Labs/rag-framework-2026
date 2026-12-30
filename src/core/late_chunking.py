"""
Late chunking
=============

Chunk vectors that have read their whole document (Günther et al., 2024,
"Late Chunking: Contextual Chunk Embeddings Using Long-Context Embedding
Models"). The usual way embeds each chunk alone, so a chunk saying "chàng
dùng búa chặt đầu nó" knows neither who "chàng" is nor what "nó" is. Here the
embedding model reads the whole document once (in overlapping windows when
it is longer than the model's context) and each chunk's vector is the mean of
the output vectors of its own tokens, which have attended to the rest of the
document. Queries are embedded as usual.

No LLM call: it costs one forward pass over each document's text instead of
one per chunk. Needs a local transformer embedding model with a fast
tokenizer (offsets), e.g. BAAI/bge-m3 through sentence-transformers.
"""

import logging
from typing import Any, Iterable, List, Optional, Protocol, Sequence, Tuple

import numpy as np

logger = logging.getLogger(__name__)

Span = Tuple[int, int]


class TokenEncoder(Protocol):
    """What late chunking needs from an embedding model."""

    max_tokens: int  # tokens read at once, special tokens excluded

    def tokenize(self, text: str) -> List[Span]:
        """Character span of every token of ``text`` (no special tokens)."""

    def encode_tokens(self, text: str, tokens: Span) -> np.ndarray:
        """Output vectors, one per token, of tokens ``[start, end)`` of ``text`` read together."""


def token_limit(max_tokens: Optional[int]) -> Optional[int]:
    """Resolve the public zero sentinel before calculating a window step."""
    if max_tokens is not None and (type(max_tokens) is not int or max_tokens < 0):
        raise ValueError("max_tokens must be a nonnegative integer or None")
    return max_tokens or None


def token_windows(count: int, size: int, overlap: int) -> List[Tuple[int, int, int, int]]:
    """
    Windows over ``count`` tokens: ``(start, end, keep_start, keep_end)``.

    Consecutive windows overlap by ``overlap`` tokens; each token is kept
    from one window only, the one where it is not near the edge (half the
    overlap goes to each side), so every kept token has context on both sides.
    """
    if type(size) is not int or size < 1:
        raise ValueError("Token window size must be a positive integer")
    if type(count) is not int or count < 0 or type(overlap) is not int:
        raise ValueError("Expected a nonnegative token count and integer overlap")
    if count <= size:
        return [(0, count, 0, count)]
    overlap = min(max(0, overlap), size // 2)
    step = size - overlap
    windows = []
    start = 0
    while True:
        end = min(start + size, count)
        keep_start = start + overlap // 2 if start > 0 else 0
        keep_end = end - (overlap - overlap // 2) if end < count else count
        windows.append((start, end, keep_start, keep_end))
        if end == count:
            return windows
        start += step


def pool_spans(
    vectors: np.ndarray, token_spans: Sequence[Span], spans: Sequence[Span], normalize: bool = True
) -> List[Optional[List[float]]]:
    """Mean of the token vectors inside each character span; None for a span without tokens."""
    if len(vectors) != len(token_spans):
        raise ValueError("Expected one vector per token")
    if not len(token_spans):
        return [None] * len(spans)
    return _pool_windows([(token_spans, vectors)], spans, normalize)


def _pool_windows(
    windows: Iterable[Tuple[Sequence[Span], np.ndarray]], spans: Sequence[Span], normalize: bool,
) -> List[Optional[List[float]]]:
    """Consume each kept row once, retaining only a running sum and count per span."""
    if not spans:
        return []
    left, right = np.asarray(spans).T
    totals = [None] * len(spans)
    counts = [0] * len(spans)
    for offsets, rows in windows:
        starts, ends = np.asarray(offsets).T
        # Spans can overlap, repeat and arrive out of order. Avoid scanning
        # every token on the page for each of them.
        candidates = (left < ends.max()) & (right > starts.min()) & (right > left)
        for i in np.flatnonzero(candidates):
            inside = (starts < right[i]) & (ends > left[i]) & (ends > starts)
            selected = rows[inside]
            if not len(selected):
                continue
            if selected.dtype.kind in "iu":
                selected = selected.astype(np.float64)
            elif selected.dtype.itemsize < 4:
                selected = selected.astype(np.float32)
            # Boolean indexing made a private copy. Carry the previous sum
            # into the first row to keep token order across window boundaries.
            if totals[i] is not None:
                selected[0] += totals[i]
            totals[i] = selected.sum(axis=0)
            counts[i] += len(selected)
    pooled = []
    for total, count in zip(totals, counts, strict=True):
        if not count:
            pooled.append(None)
            continue
        vector = total / count
        if normalize:
            vector = vector / (np.linalg.norm(vector) or 1.0)
        if not np.isfinite(vector).all():
            raise ValueError("Expected a finite pooled vector")
        pooled.append(vector.astype(float).tolist())
    return pooled


class LateChunker:
    """Embeds chunks of a document as spans of the whole document's token vectors."""

    def __init__(self, encoder: TokenEncoder, max_tokens: Optional[int] = None,
                 overlap_tokens: int = 256, normalize: bool = True):
        """
        Args:
            encoder: The embedding model, read token by token
            max_tokens: Tokens read at once (default: the model's limit)
            overlap_tokens: Tokens shared by consecutive windows of a long document
            normalize: Unit-length vectors, as the model's own embeddings
        """
        self.encoder = encoder
        if type(encoder.max_tokens) is not int or encoder.max_tokens < 1:
            raise ValueError("Encoder max_tokens must leave room for content tokens")
        self.max_tokens = min(token_limit(max_tokens) or encoder.max_tokens, encoder.max_tokens)
        self.overlap_tokens = overlap_tokens
        self.normalize = normalize

    def embed_spans(self, text: str, spans: Sequence[Span]) -> List[Optional[List[float]]]:
        """
        One vector per character span ``(start, end)`` of ``text``.

        None for a span that covers no token (embed that chunk the usual way).
        """
        if not spans:
            return []
        token_spans = self.encoder.tokenize(text)
        if not token_spans:
            return [None] * len(spans)
        if any(type(a) is not int or type(b) is not int or not 0 <= a <= b <= len(text)
               for a, b in token_spans):
            raise ValueError("Invalid token character offsets")
        return _pool_windows(self._windows(text, token_spans), spans, self.normalize)

    def _windows(self, text: str, token_spans: Sequence[Span]):
        dimension = None
        for start, end, keep_start, keep_end in token_windows(
            len(token_spans), self.max_tokens, self.overlap_tokens
        ):
            vectors = np.asarray(self.encoder.encode_tokens(text, (start, end)))
            if (vectors.ndim != 2 or vectors.shape[0] != end - start or not vectors.shape[1]
                    or vectors.dtype.kind not in "iuf" or (dimension and vectors.shape[1] != dimension)):
                raise ValueError("Expected one vector per token with a consistent dimension")
            if not np.isfinite(vectors).all():
                raise ValueError("Expected finite token vectors")
            dimension = vectors.shape[1]
            yield token_spans[keep_start:keep_end], vectors[keep_start - start:keep_end - start]


class SentenceTransformerTokens:
    """TokenEncoder over a sentence-transformers model: its transformer's token outputs."""

    def __init__(self, model: Any):
        tokenizer = model.tokenizer
        if not getattr(tokenizer, "is_fast", False):
            raise ValueError("late chunking needs a fast tokenizer (character offsets)")
        self.model = model
        self.tokenizer = tokenizer
        # The special tokens the model expects around a text, found by example.
        with_special = tokenizer("a", add_special_tokens=True)["input_ids"]
        plain = tokenizer("a", add_special_tokens=False)["input_ids"]
        at = next(i for i in range(len(with_special)) if with_special[i:i + len(plain)] == plain)
        self._prefix, self._suffix = with_special[:at], with_special[at + len(plain):]
        self.max_tokens = int(model.max_seq_length) - len(self._prefix) - len(self._suffix)
        self._ids_cache: Tuple[Optional[str], List[int]] = (None, [])

    def _ids_and_spans(self, text: str):
        encoded = self.tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)
        if len(encoded["input_ids"]) != len(encoded["offset_mapping"]):
            raise ValueError("Expected one offset per token ID")
        return encoded["input_ids"], [tuple(span) for span in encoded["offset_mapping"]]

    def tokenize(self, text: str) -> List[Span]:
        ids, spans = self._ids_and_spans(text)
        self._ids_cache = (text, ids)
        return spans

    def encode_tokens(self, text: str, tokens: Span) -> np.ndarray:
        import torch

        cached_text, ids = self._ids_cache
        if cached_text != text:
            ids, _ = self._ids_and_spans(text)
            self._ids_cache = (text, ids)
        start, end = tokens
        input_ids = self._prefix + ids[start:end] + self._suffix
        features = {
            "input_ids": torch.tensor([input_ids], device=self.model.device),
            "attention_mask": torch.ones(1, len(input_ids), dtype=torch.long, device=self.model.device),
        }
        with torch.inference_mode():
            batch = self.model.forward(features)["token_embeddings"]
        if batch.ndim != 3 or batch.shape[:2] != (1, len(input_ids)):
            raise ValueError("Expected one output per input token including special tokens")
        output = batch[0]
        first = len(self._prefix)
        return output[first:first + end - start].float().cpu().numpy()


def late_chunker_for(embeddings: Any, **options: Any) -> Optional[LateChunker]:
    """A LateChunker over a LangChain HuggingFace embeddings object; None when it is not one."""
    model = getattr(embeddings, "client", None) or getattr(embeddings, "_client", None)
    if model is None or not hasattr(model, "tokenizer") or not hasattr(model, "forward"):
        return None
    try:
        encoder = SentenceTransformerTokens(model)
    except Exception as e:
        logger.warning(f"Late chunking is not available for this embedding model: {e}")
        return None
    return LateChunker(encoder, **options)
