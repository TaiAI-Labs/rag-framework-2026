import pytest

from src.books.automatic_entity_extraction import propose_entity_bindings
from src.books.entity_attribute_binding import prepare_entity_bindings
from src.books.entity_resolution import prepare_entity_resolution, resolve_reviewed_entity_pairs
from tests.test_book_cross_book_relations import fixture


def inputs():
    entries, topics, _, claims, topic, _ = fixture()
    proposals = propose_entity_bindings(entries, topics, claims, topic)["proposals"]
    bundle = prepare_entity_bindings(entries, topics, claims, topic, proposals)
    reviews = [{"reviewer_id": name, "bundle_digest": bundle["digest"],
                "labels": {row["id"]: "supported" for row in bundle["bindings"]}}
               for name in ("x", "y")]
    return entries, topics, claims, topic, proposals, reviews


def declarations(args, first="same_entity", second="same_entity"):
    bundle = prepare_entity_resolution(*args)
    return [{"reviewer_id": name, "bundle_digest": bundle["digest"],
             "labels": {row["id"]: label for row in bundle["pairs"]}}
            for name, label in (("p", first), ("q", second))]


def test_exact_names_are_candidates_not_automatic_identity():
    args = inputs()
    bundle = prepare_entity_resolution(*args)
    assert bundle["eligible_pairs"] == 1 and bundle["budget_omitted_pairs"] == 0
    assert bundle["pairs"] == [{"id": "E1", "left": "B1", "right": "B2",
                               "signal": "normalized_literal_match"}]
    for mention in bundle["mentions"]:
        span = mention["entity"]
        assert span["text"] == mention["claim_text"][span["start"]:span["end"]]
        assert mention["evidence"] and mention["edition"] == "v1"
    result = resolve_reviewed_entity_pairs(*args, declarations(args))
    assert result["counts"] == {"same_entity": 1, "different_entity": 0, "unresolved": 0}
    assert not result["entities_merged"] and not result["transitive_closure"]
    assert not result["entity_resolution_verified"] and not result["production_approved"]
    assert result == resolve_reviewed_entity_pairs(*args, declarations(args))


@pytest.mark.parametrize("first,second,expected", [
    ("different_entity", "different_entity", "different_entity"),
    ("same_entity", "different_entity", "unresolved"),
    ("uncertain", "uncertain", "unresolved"),
])
def test_homonyms_and_disagreement(first, second, expected):
    args = inputs()
    result = resolve_reviewed_entity_pairs(*args, declarations(args, first, second))
    assert result["counts"][expected] == 1
    assert not result["entities_merged"]


def test_excluded_binding_never_becomes_candidate():
    args = inputs()
    args[5][1]["labels"]["B2"] = "uncertain"
    bundle = prepare_entity_resolution(*args)
    assert len(bundle["mentions"]) == 1 and bundle["pairs"] == []
    result = resolve_reviewed_entity_pairs(*args, declarations(args))
    assert result["pair_ledger"] == []


@pytest.mark.parametrize("damage", ["stale", "same", "missing", "invalid"])
def test_bad_identity_review_rejected(damage):
    args = inputs()
    reviews = declarations(args)
    if damage == "stale":
        reviews[0]["bundle_digest"] = "old"
    elif damage == "same":
        reviews[1]["reviewer_id"] = "Ｐ"
    elif damage == "missing":
        reviews[0]["labels"] = {}
    else:
        reviews[0]["labels"]["E1"] = "merge"
    with pytest.raises(ValueError):
        resolve_reviewed_entity_pairs(*args, reviews)


@pytest.mark.parametrize("limit", [0, 257, True])
def test_pair_budget_validation(limit):
    with pytest.raises(ValueError, match="pair budget"):
        prepare_entity_resolution(*inputs(), limit=limit)
