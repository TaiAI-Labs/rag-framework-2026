"""Experimental packed BM25; not registered as a runtime engine.

Two passes over immutable frequency rows, first-occurrence IDF order,
contiguous int32 payloads and int64 offsets. No prefix reuse or promotion.
"""
import math

import numpy as np

MAX_BUFFER_BYTES = 256 * 1024 * 1024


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
        # Bound payload, offsets, cursor and denominator allocations; Python
        # dictionary/list overhead is separate, not included in this bound.
        if 8 * total + 8 * (2 * len(df) + 1 + len(rows)) > MAX_BUFFER_BYTES:
            raise ValueError("Packed BM25 buffer budget exceeded")
        instance._ordinal = {token: i for i, token in enumerate(df)}
        offsets = np.empty(len(df) + 1, dtype=np.int64)
        offsets[0] = 0
        for i, count in enumerate(df.values()):
            offsets[i + 1] = offsets[i] + count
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
        instance.idf = {}
        negative = []
        acc = 0.0
        for token, count in df.items():
            value = math.log(len(rows) - count + 0.5) - math.log(count + 0.5)
            instance.idf[token] = value
            acc += value
            if value < 0:
                negative.append(token)
        instance.average_idf = acc / len(df) if df else 0.0
        floor = epsilon * instance.average_idf
        for token in negative:
            instance.idf[token] = floor
        instance.avgdl = sum(lengths) / len(rows) if rows else 0.0
        denominator = (k1 * (1 - b + b * np.asarray(lengths) / instance.avgdl)
                       if instance.avgdl else np.zeros(len(rows)))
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
            scores[ids] += (self.idf.get(token) or 0) * (
                counts * (self.k1 + 1) / (counts + self._denominator[ids])
            )
        return scores

    @property
    def posting_buffer_bytes(self):
        return self._ids.nbytes + self._counts.nbytes
