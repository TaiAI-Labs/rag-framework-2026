from array import array

import numpy as np
import pytest

from scripts.benchmark_compact_objects import (
    backing_owner, frequency_accounting, ordered_equal, posting_accounting, unique_size,
)
from src.core.compact_bm25 import CompactBM25


def test_ordered_equivalence_not_plain_mapping_equality():
    a = {"x": 1, "y": 2}
    b = {"y": 2, "x": 1}
    assert a == b
    assert not ordered_equal(a, b)
    assert ordered_equal(a, dict(a))
    assert not ordered_equal(a, {"x": 1})


def test_frequency_counts_shared_identity_without_mutation():
    a = {"x": 1}
    b = {"x": 1}
    cache = {"one": (a, b), "two": (a, a), "three": (a, {"y": 1})}
    before = {k: tuple(dict(row) for row in pair) for k, pair in cache.items()}
    result = frequency_accounting(cache)
    assert result["entries"] == 3
    assert result["ordered_equivalent_pairs"] == 2
    assert result["already_shared_pairs"] == 1
    assert result["frequency_maps"]["objects"] == 3
    assert cache == before
    assert cache["one"][0] is not cache["one"][1]


def test_empty_frequency_accounting():
    result = frequency_accounting({})
    assert result["entries"] == result["frequency_maps"]["objects"] == 0


def test_unique_size_counts_identity_not_equality():
    a, b = [], []
    assert unique_size([a, a, b])["objects"] == 2


def test_backing_owner_of_slices_and_memoryview():
    owner = array("i", [1, 2, 3])
    view = np.frombuffer(owner, dtype=np.int32)
    assert backing_owner(view) is owner
    assert backing_owner(view[1:]) is owner
    assert backing_owner(memoryview(owner)) is owner


def test_posting_accounting_matches_existing_logical_bytes():
    a = CompactBM25([["x", "x", "y"], ["y"]])
    b = CompactBM25([["x"], ["y"]])
    result = posting_accounting([a, b])
    assert result["distinct_indexes"] == 2
    assert result["logical_postings"] == 5
    assert result["logical_posting_bytes"] == 40
    assert result["ndarray_views"]["objects"] == 8
    assert result["backing_owners"]["objects"] == 8
    assert result["categories_not_additive"]
    assert posting_accounting([a, a])["logical_posting_bytes"] == a.posting_buffer_bytes


def test_posting_accounting_does_not_change_scores():
    index = CompactBM25([["x", "y"], ["x"], ["z"]])
    before = index.get_scores(["x", "x", "y"])
    posting_accounting([index])
    np.testing.assert_array_equal(index.get_scores(["x", "x", "y"]), before)


def test_empty_index():
    result = posting_accounting([CompactBM25([])])
    assert result["logical_posting_bytes"] == 0
    assert result["ndarray_views"]["objects"] == 0


def test_reject_writable_postings():
    index = CompactBM25([["x"]])
    index._postings["x"][0].setflags(write=True)
    with pytest.raises(ValueError, match="representation"):
        posting_accounting([index])
