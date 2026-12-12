from collections import Counter
import random

import numpy as np
import pytest

from scripts.packed_bm25_prototype import PackedBM25
from src.core.compact_bm25 import CompactBM25


@pytest.mark.parametrize("seed", range(8))
def test_random_exact_parity(seed):
    rng = random.Random(seed)
    rows = [dict(Counter(["common", *rng.choices(["a", "b", "c", "rare"], k=i % 9)]))
            for i in range(80)] + [{}, {"unique": 1}]
    control = CompactBM25.from_frequencies(rows)
    packed = PackedBM25.from_frequencies(rows)
    assert list(control.idf) == list(packed.idf)
    assert control.idf == packed.idf
    assert control.average_idf == packed.average_idf
    assert packed.posting_buffer_bytes == control.posting_buffer_bytes
    for q in ([], ["a"], ["common", "a", "a"], ["rare", "unique"], ["missing"]):
        np.testing.assert_array_equal(packed.get_scores(q), control.get_scores(q))
        np.testing.assert_array_equal(np.argsort(packed.get_scores(q)), np.argsort(control.get_scores(q)))


@pytest.mark.parametrize("rows", [[], [{}], [{}, {}], [{"x": 1}], [{"x": 1, "y": 3}, {"y": 1, "x": 2}],
                                  [{"thạch_sanh": 2, "tinh": 1}, {"thach": 1, "sanh": 1}]])
def test_edge_parity(rows):
    a, b = CompactBM25.from_frequencies(rows), PackedBM25.from_frequencies(rows)
    for q in ([], ["x", "x", "y"], ["thạch_sanh", "tinh"], ["thach", "sanh"], ["missing"]):
        np.testing.assert_array_equal(a.get_scores(q), b.get_scores(q))
    assert list(a.idf) == list(b.idf)


def test_new_generation_does_not_change_old():
    rows = [{"a": 1, "b": 2}, {"c": 3}, {"a": 4}]
    old = PackedBM25.from_frequencies(rows)
    before = old.get_scores(["a", "c"])
    for edited in (rows[::-1], rows[:-1], rows + [{"z": 2}], [rows[1], {"a": 9}]):
        new = PackedBM25.from_frequencies(edited)
        np.testing.assert_array_equal(new.get_scores(["a", "z", "c"]),
                                      CompactBM25.from_frequencies(edited).get_scores(["a", "z", "c"]))
        np.testing.assert_array_equal(old.get_scores(["a", "c"]), before)
    assert all(not a.flags.writeable for a in (old._ids, old._counts, old._offsets, old._denominator))


@pytest.mark.parametrize("count", [0, -1, True, 1.5, 2**31])
def test_invalid_counts_rejected(count):
    with pytest.raises(ValueError):
        PackedBM25.from_frequencies([{"x": count}])


def test_budget_rejected_before_payload(monkeypatch):
    monkeypatch.setattr("scripts.packed_bm25_prototype.MAX_BUFFER_BYTES", 1)
    with pytest.raises(ValueError, match="budget"):
        PackedBM25.from_frequencies([{"x": 1}])
