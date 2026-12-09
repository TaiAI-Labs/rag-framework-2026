import pytest

from src.books.entity_attribute_binding import assemble_entity_bindings, prepare_entity_bindings
from tests.test_book_cross_book_relations import fixture


def inputs():
    entries, topics, _, claims, topic_reviews, _ = fixture()
    proposals = [{"claim_id": "W1.C1.K1", "spans": {
        "entity": {"start": 0, "end": 3}, "attribute": {"start": 4, "end": 15}}}]
    return entries, topics, claims, topic_reviews, proposals


def reviews(args):
    bundle = prepare_entity_bindings(*args)
    return [{"reviewer_id": n, "bundle_digest": bundle["digest"],
             "labels": {"B1": "supported"}} for n in ("x", "y")]


def test_exact_claim_spans_and_source():
    args = inputs()
    result = assemble_entity_bindings(*args, reviews(args))
    assert result["counts"] == {"included": 1, "rejected": 0, "unresolved": 0}
    binding = result["bindings"][0]
    claim = result["topic_map"]["topics"][0]["claims"][0]
    for span in binding["spans"].values():
        assert span["text"] == claim["text"][span["start"]:span["end"]]
    assert claim["evidence"]
    assert not result["semantic_verified"] and not result["production_approved"]
    assert result == assemble_entity_bindings(*args, reviews(args))


@pytest.mark.parametrize("label,status", [("rejected", "unresolved"), ("uncertain", "unresolved")])
def test_disagreement(label, status):
    args = inputs()
    declarations = reviews(args)
    declarations[1]["labels"]["B1"] = label
    result = assemble_entity_bindings(*args, declarations)
    assert result["bindings"] == []
    assert result["counts"][status] == 1


def test_both_reject():
    args = inputs()
    declarations = reviews(args)
    for row in declarations:
        row["labels"]["B1"] = "rejected"
    assert assemble_entity_bindings(*args, declarations)["counts"]["rejected"] == 1


@pytest.mark.parametrize("damage", ["unknown", "excluded", "overlap", "negative", "bool",
                                    "duplicate", "missing_role", "out_of_bounds"])
def test_invalid_proposals(damage):
    args = inputs()
    proposal = args[4][0]
    if damage == "unknown":
        proposal["claim_id"] = "W9.C1.K1"
    elif damage == "excluded":
        args[3][1]["labels"]["W1.C1.K1"] = "uncertain"
    elif damage == "overlap":
        proposal["spans"]["attribute"]["start"] = 1
    elif damage == "negative":
        proposal["spans"]["entity"]["start"] = -1
    elif damage == "bool":
        proposal["spans"]["entity"]["start"] = False
    elif damage == "duplicate":
        args[4].append(proposal)
    elif damage == "missing_role":
        del proposal["spans"]["entity"]
    else:
        proposal["spans"]["attribute"]["end"] = 999
    with pytest.raises(ValueError):
        prepare_entity_bindings(*args)


@pytest.mark.parametrize("damage", ["stale", "same_reader", "missing", "invalid"])
def test_review_validation(damage):
    args = inputs()
    declarations = reviews(args)
    if damage == "stale":
        declarations[1]["bundle_digest"] = "old"
    elif damage == "same_reader":
        declarations[1]["reviewer_id"] = "Ｘ"
    elif damage == "missing":
        declarations[1]["labels"] = {}
    else:
        declarations[1]["labels"]["B1"] = "true"
    with pytest.raises(ValueError):
        assemble_entity_bindings(*args, declarations)
