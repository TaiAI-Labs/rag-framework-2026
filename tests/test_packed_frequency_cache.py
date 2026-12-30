"""Order, sharing and refresh invariants of the packed BM25 cache."""
from collections import Counter
from dataclasses import FrozenInstanceError
import random

import numpy as np
import pytest
from langchain_core.documents import Document

from src.core.compact_bm25 import CompactBM25, PrefixCompactBM25, frequency_corpus
from src.core.packed_bm25 import PackedBM25, packed_rows
from src.core.retriever import RetrieverManager


def test_share_only_if_ordered_counts_are_identical():
    encode = packed_rows()
    for primary, folded in (([], []), (["a"], ["a"]), (["a", "a", "b"], ["a", "b", "a"])):
        left, right = encode(primary, folded)
        assert left is right
        assert list(left.items()) == list(Counter(primary).items())
        assert list(left.values()) == list(Counter(primary).values())
        assert dict(left) == dict(Counter(primary))
        assert left.get("absent") is None
        with pytest.raises(KeyError):
            left["absent"]
        with pytest.raises(FrozenInstanceError):
            left._tokens = ()
    for other in (["b", "a"], ["a", "a", "b"], ["á", "b"]):
        left, right = encode(["a", "b"], other)
        assert left is not right
        assert list(right.items()) == list(Counter(other).items())


def test_pool_is_bounded_local_and_still_reuses_early_tokens(monkeypatch):
    monkeypatch.setattr("src.core.packed_bm25.MAX_POOL_TOKENS", 1)
    encode = packed_rows()

    def tokens():
        return ["shared-token".encode().decode(), "outside-token".encode().decode()]

    first, _ = encode(tokens(), [])
    second, _ = encode(tokens(), [])
    independent, _ = packed_rows()(tokens(), [])
    assert first == second == independent
    assert first._tokens[0] is second._tokens[0]
    assert first._tokens[1] is not second._tokens[1]
    assert first._tokens[0] is not independent._tokens[0]


def test_shared_index_splits_and_rejoins_on_refresh(monkeypatch):
    monkeypatch.setenv("RAG_BM25_ENGINE", "packed")
    monkeypatch.setattr(RetrieverManager, "_tokenize_for_bm25", lambda _, s: s.lower().split())

    def build(texts, previous=None):
        return RetrieverManager(
            None, documents=[Document(page_content=s) for s in texts], use_hybrid=True,
            previous_frequency_cache=previous and previous._bm25_frequency_cache,
        )

    base = ["alpha alpha", "beta", "alpha alpha", ""]
    first = build(base)
    assert first._bm25 is first._bm25_folded
    assert first._bm25_frequency_stats == {"hits": 1, "misses": 3}
    snapshot = first._bm25_scores("alpha").tobytes()
    split = build([*base, "Đỏ"], first)
    assert split._bm25 is not split._bm25_folded
    assert "đỏ" in split._bm25.idf and "do" in split._bm25_folded.idf
    assert split._bm25_frequency_stats == {"hits": 4, "misses": 1}
    assert split._bm25_frequency_cache["beta"] is first._bm25_frequency_cache["beta"]
    same = build(base, split)
    assert same._bm25 is same._bm25_folded and same._bm25 is not first._bm25
    assert same._bm25_frequency_stats == {"hits": 4, "misses": 0}
    assert "Đỏ" not in same._bm25_frequency_cache
    for index in first, same:
        assert index._bm25_scores("alpha").tobytes() == snapshot


@pytest.mark.parametrize("seed", range(4))
def test_ordered_idf_and_scores_through_cache_edits(monkeypatch, seed):
    rng = random.Random(seed)
    monkeypatch.setattr("src.core.packed_bm25.MAX_POOL_TOKENS", seed)
    choices = ["táo", "táo", "tạo", "đỏ", "hồ", "chung", "chung", "xanh", "a", "b"]
    docs = [Document(page_content=" ".join(rng.choices(choices, k=i % 11))) for i in range(73)]
    cache = None
    previous = None
    for batch in (docs, docs + docs[:5], docs[::-1], docs[::2]):
        args = batch, str.split, RetrieverManager._tokenize_folded
        primary, folded, cache, _ = frequency_corpus(*args, cache, encode=packed_rows())
        ref, ref_folded, _, _ = frequency_corpus(*args)
        for rows, control in ((primary, ref), (folded, ref_folded)):
            assert [list(r.items()) for r in rows] == [list(r.items()) for r in control]
            packed = PackedBM25.from_frequencies(rows)
            compact = CompactBM25.from_frequencies(control)
            assert list(packed.idf.items()) == list(compact.idf.items())
            assert not packed._weights.flags.writeable
            with pytest.raises(TypeError):
                packed.idf["x"] = 1.0
            with pytest.raises(ValueError):
                packed._weights[0] = 12
            for words in [choices, ["do", "tao", "tao", "chung"], ["absent"]]:
                expected = compact.get_scores(words)
                assert packed.get_scores(words).tobytes() == expected.tobytes()
                np.testing.assert_array_equal(np.argsort(packed.get_scores(words)), np.argsort(expected))
        # A configuration change can hand these rows back to the prefix builder.
        previous = PrefixCompactBM25.from_frequencies(primary, previous=previous)
        assert previous.get_scores(choices).tobytes() == CompactBM25.from_frequencies(ref).get_scores(choices).tobytes()


def test_idf_buffer_included_in_build_budget(monkeypatch):
    # One posting, two offsets, one cursor, one weight, one denominator.
    monkeypatch.setattr("src.core.packed_bm25.MAX_BUFFER_BYTES", 47)
    with pytest.raises(ValueError, match="budget"):
        PackedBM25.from_frequencies([{"a": 1}])
    monkeypatch.setattr("src.core.packed_bm25.MAX_BUFFER_BYTES", 48)
    assert PackedBM25.from_frequencies([{"a": 1}]).posting_buffer_bytes == 8


@pytest.mark.parametrize("k1,b,epsilon", [(1.9, 0.41, 0.2), (1.2, 1.0, 0.0), (2.0, 0, 0.51)])
def test_nondefault_parameters_preserve_denominator_and_score_bits(k1, b, epsilon):
    rows = [{"a": i, "b": 2} for i in range(1, 51)] + [{}, {"c": 1}]
    compact = CompactBM25.from_frequencies(rows, k1, b, epsilon)
    packed = PackedBM25.from_frequencies(rows, k1, b, epsilon)
    assert packed._denominator.tobytes() == compact._denominator.tobytes()
    for query in [["a", "b", "a"], ["c"], []]:
        assert packed.get_scores(query).tobytes() == compact.get_scores(query).tobytes()
