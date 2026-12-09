import pytest

from src.books.automatic_entity_extraction import literal_proposal, propose_entity_bindings
from tests.test_book_cross_book_relations import fixture


@pytest.mark.parametrize("text,expected", [
    ("Kho cần giữ khô.", {"entity": "Kho", "attribute": "cần giữ khô"}),
    ("Cây nên tưới nước nếu đất khô.", {"entity": "Cây", "attribute": "nên tưới nước",
                                        "condition": "đất khô"}),
    ("Kho không được để ẩm.", {"entity": "Kho", "attribute": "không được để ẩm"}),
])
def test_literal_offsets(text, expected):
    spans = literal_proposal(text)
    assert {k: text[v["start"]:v["end"]] for k, v in spans.items()} == expected


@pytest.mark.parametrize("text", ["Kho khô.", "Kho cần khô và sạch.",
                                  "Kho cần khô. Cây cần nước.",
                                  "Nếu trời mưa kho cần khô.",
                                  "Khi trời mưa kho cần khô.",
                                  "  NẾU trời mưa kho cần khô.",
                                  "Kho cần khô nếu mưa khi tối.",
                                  "Kho cần giữ khô, sạch."])
def test_abstains_on_unsupported_grammar(text):
    assert literal_proposal(text) is None


def test_review_bundle_and_limit():
    entries, topics, _, claims, reviews, _ = fixture()
    result = propose_entity_bindings(entries, topics, claims, reviews, limit=1)
    assert len(result["proposals"]) == 1
    assert result["binding_bundle_digest"]
    assert [r["status"] for r in result["ledger"]] == ["proposed", "budget_omitted"]
    assert not result["semantic_verified"]
    assert result == propose_entity_bindings(entries, topics, claims, reviews, limit=1)


def test_excluded_claim_is_not_proposed():
    entries, topics, _, claims, reviews, _ = fixture()
    reviews[1]["labels"]["W1.C1.K1"] = "uncertain"
    result = propose_entity_bindings(entries, topics, claims, reviews)
    assert [p["claim_id"] for p in result["proposals"]] == ["W2.C1.K1"]


@pytest.mark.parametrize("limit", [0, 257, True])
def test_invalid_limit(limit):
    entries, topics, _, claims, reviews, _ = fixture()
    with pytest.raises(ValueError):
        propose_entity_bindings(entries, topics, claims, reviews, limit=limit)
