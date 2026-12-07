import pytest

from src.books.cross_book_semantic_matching import propose_semantic_pairs
from src.books.cross_book_relations import prepare_cross_book_relations
from tests.test_book_cross_book_relations import fixture


def propose(args, encoder=lambda _: [1.0, 0.0], **options):
    return propose_semantic_pairs(args[0], args[1], args[3], args[4], encoder,
                                  model_id="fixture", **options)


def test_candidates_feed_existing_review_protocol():
    args = fixture()
    result = propose(args)
    assert result["pairs"] == args[2]
    assert result["candidates"][0]["similarity"] == 1.0
    assert not result["semantic_verified"] and not result["production_approved"]
    assert result == propose(args)
    assert prepare_cross_book_relations(args[0], args[1], result["pairs"])["pairs"][0]["id"] == "R1"


@pytest.mark.parametrize("damage", ["excluded", "different_topic", "unresolved"])
def test_only_reviewed_same_topic_candidates(damage):
    args = fixture()
    if damage == "excluded":
        args[3]["book-2"][1]["labels"]["C1.K1"] = "uncertain"
    elif damage == "different_topic":
        for review in args[4]:
            review["labels"]["W2.C1.K1"] = "T2"
    else:
        args[4][1]["labels"]["W2.C1.K1"] = "uncertain"
    assert propose(args)["pairs"] == []


def test_threshold_rejects_orthogonal_vectors():
    values = iter(([1.0, 0.0], [0.0, 1.0]))
    result = propose(fixture(), lambda _: next(values))
    assert result["eligible_pair_count"] == 1
    assert result["pairs"] == []


@pytest.mark.parametrize("vector", [[], [0.0], [float("nan")], [float("inf")], [True]])
def test_invalid_vector_fails_closed(vector):
    with pytest.raises(ValueError):
        propose(fixture(), lambda _: vector)


def test_dimension_mismatch():
    values = iter(([1.0], [1.0, 2.0]))
    with pytest.raises(ValueError):
        propose(fixture(), lambda _: next(values))


@pytest.mark.parametrize("options", [{"limit": 257}, {"limit": True},
                                     {"min_similarity": float("nan")}, {"min_similarity": -1}])
def test_invalid_budget(options):
    with pytest.raises(ValueError):
        propose(fixture(), **options)
