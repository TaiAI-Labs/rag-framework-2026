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
from typing import Any, List, Optional, Protocol, Sequence, Tuple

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


def token_windows(count: int, size: int, overlap: int) -> List[Tuple[int, int, int, int]]:
    """
    Windows over ``count`` tokens: ``(start, end, keep_start, keep_end)``.

    Consecutive windows overlap by ``overlap`` tokens; each token is kept
    from one window only, the one where it is not near the edge (half the
    overlap goes to each side), so every kept token has context on both sides.
    """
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
    starts = np.array([start for start, _ in token_spans])
    ends = np.array([end for _, end in token_spans])
    pooled = []
    for start, end in spans:
        inside = (starts < end) & (ends > start) & (ends > starts)
        if not inside.any():
            pooled.append(None)
            continue
        vector = vectors[inside].mean(axis=0)
        if normalize:
            vector = vector / (np.linalg.norm(vector) or 1.0)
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
        self.max_tokens = min(max_tokens or encoder.max_tokens, encoder.max_tokens)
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
        parts = []
        for start, end, keep_start, keep_end in token_windows(
            len(token_spans), self.max_tokens, self.overlap_tokens
        ):
            vectors = self.encoder.encode_tokens(text, (start, end))
            parts.append(vectors[keep_start - start:keep_end - start])
        return pool_spans(np.concatenate(parts), token_spans, spans, normalize=self.normalize)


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
            output = self.model.forward(features)["token_embeddings"][0]
        first = len(self._prefix)
        return output[first:first + end - start].float().cpu().numpy()


def late_chunker_for(embeddings: Any, **options: Any) -> Optional[LateChunker]:
    """A LateChunker over a LangChain HuggingFace embeddings object; None when it is not one."""
    model = getattr(embeddings, "client", None) or getattr(embeddings, "_client", None)
    if model is None or not hasattr(model, "tokenizer") or not hasattr(model, "forward"):
        return None
    try:
        return LateChunker(SentenceTransformerTokens(model), **options)
    except Exception as e:
        logger.warning(f"Late chunking is not available for this embedding model: {e}")
        return None
