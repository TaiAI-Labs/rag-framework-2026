"""Opt-in packed BM25 with immutable posting buffers per index generation.

Two passes over immutable frequency rows, first-occurrence IDF order,
contiguous int32 payloads and int64 offsets. No prefix reuse.
"""
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import repeat
import math

import numpy as np

MAX_BUFFER_BYTES = 256 * 1024 * 1024
MAX_POOL_TOKENS = 65_536


@dataclass(frozen=True, slots=True, eq=False)
class _FrequencyRow(Mapping):
    """Private refresh cache. Preserve first-seen order and avoid a dict per row."""
    _tokens: tuple[str, ...]
    _counts: tuple[int, ...] | None

    @classmethod
    def from_tokens(cls, tokens, pool):
        counts = Counter(tokens)
        # Keep the pool local to this generation. Avoid retaining a global
        # vocabulary or growing a second full dictionary on high-cardinality data.
        keys = tuple(pool.setdefault(t, t) if len(pool) < MAX_POOL_TOKENS
                     else pool.get(t, t) for t in counts)
        return cls(keys, None if all(n == 1 for n in counts.values()) else tuple(counts.values()))

    def __len__(self):
        return len(self._tokens)

    def __iter__(self):
        return iter(self._tokens)

    def __getitem__(self, key):
        try:
            index = self._tokens.index(key)
        except ValueError:
            raise KeyError(key) from None
        return self._counts[index] if self._counts is not None else 1

    def items(self):
        # Both index builders consume ordered pairs in a single linear pass.
        return zip(self._tokens, self._counts if self._counts is not None else repeat(1))

    def values(self):
        return self._counts if self._counts is not None else repeat(1, len(self))


def packed_rows():
    """Build both views with generation-local token sharing, never mutate a previous row."""
    pool = {}

    def encode(primary, folded):
        first = _FrequencyRow.from_tokens(primary, pool)
        if primary == folded:
            return first, first
        second = _FrequencyRow.from_tokens(folded, pool)
        # Mapping equality ignores order. IDF accumulation must retain it.
        if first._tokens == second._tokens and first._counts == second._counts:
            return first, first
        return first, second

    return encode


class _IdfView(Mapping):
    """Preserve the read API and order without retaining a second token dictionary."""
    __slots__ = ("_ordinal", "_values")

    def __init__(self, ordinal, values):
        self._ordinal = ordinal
        self._values = values

    def __getitem__(self, key):
        return float(self._values[self._ordinal[key]])

    def __iter__(self):
        return iter(self._ordinal)

    def __len__(self):
        return len(self._ordinal)


class PackedBM25:
    @classmethod
    def from_frequencies(cls, frequencies, k1=1.5, b=0.75, epsilon=0.25):
        rows = tuple(frequencies)
        instance = cls()
        instance.k1, instance.b, instance.epsilon = k1, b, epsilon
        instance.corpus_size = len(rows)
        if len(rows) >= 2**31:
            raise ValueError("Packed BM25 document capacity exceeded")
        lengths = []
        df = {}
        for row in rows:
            length = 0
            for token, count in row.items():
                if type(count) is not int or not 0 < count < 2**31:
                    raise ValueError("Invalid packed frequency")
                length += count
                df[token] = df.get(token, 0) + 1
            if length >= 2**31:
                raise ValueError("Packed BM25 length capacity exceeded")
            lengths.append(length)
        total = sum(df.values())
        # Bound payload, offsets, cursor, IDF and denominator allocations. Python
        # dictionary/list overhead is separate, not included in this bound.
        if 8 * total + 8 * (3 * len(df) + 1 + len(rows)) > MAX_BUFFER_BYTES:
            raise ValueError("Packed BM25 buffer budget exceeded")
        offsets = np.empty(len(df) + 1, dtype=np.int64)
        weights = np.empty(len(df), dtype=np.float64)
        offsets[0] = 0
        acc = 0.0
        for i, (token, count) in enumerate(df.items()):
            offsets[i + 1] = offsets[i] + count
            value = math.log(len(rows) - count + 0.5) - math.log(count + 0.5)
            weights[i] = value
            acc += value
            # Replacing values preserves insertion order and dictionary capacity.
            df[token] = i
        instance._ordinal = df
        instance.average_idf = acc / len(df) if df else 0.0
        weights[weights < 0] = epsilon * instance.average_idf
        weights.setflags(write=False)
        instance._weights = weights
        instance.idf = _IdfView(df, weights)
        cursor = offsets[:-1].copy()
        ids = np.empty(total, dtype=np.int32)
        counts = np.empty(total, dtype=np.int32)
        for index, row in enumerate(rows):
            for token, count in row.items():
                ordinal = instance._ordinal[token]
                pos = cursor[ordinal]
                if pos >= offsets[ordinal + 1]:
                    raise ValueError("Frequency rows changed during build")
                ids[pos] = index
                counts[pos] = count
                cursor[ordinal] += 1
        if not np.array_equal(cursor, offsets[1:]):
            raise ValueError("Incomplete packed postings")
        del cursor
        instance.avgdl = sum(lengths) / len(rows) if rows else 0.0
        # Preserve the compact engine's operation order in a single float buffer.
        denominator = np.asarray(lengths, dtype=np.float64)
        if instance.avgdl:
            denominator *= b
            denominator /= instance.avgdl
            denominator += 1 - b
            denominator *= k1
        for values in (ids, counts, offsets, denominator):
            values.setflags(write=False)
        instance._ids, instance._counts = ids, counts
        instance._offsets, instance._denominator = offsets, denominator
        return instance

    def get_scores(self, query):
        scores = np.zeros(self.corpus_size)
        for token in query:
            ordinal = self._ordinal.get(token)
            if ordinal is None:
                continue
            start, end = self._offsets[ordinal:ordinal + 2]
            ids = self._ids[start:end]
            counts = self._counts[start:end]
            scores[ids] += (float(self._weights[ordinal]) or 0) * (
                counts * (self.k1 + 1) / (counts + self._denominator[ids])
            )
        return scores

    @property
    def posting_buffer_bytes(self):
        return self._ids.nbytes + self._counts.nbytes
