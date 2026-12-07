from dataclasses import asdict, is_dataclass
import json

import pytest

from scripts.book_cross_book_relations import main
from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.cross_book_relations import compare_cross_book_relations, prepare_cross_book_relations
from src.core.book_intelligence import BookChapter


def fixture():
    entries, reviews = [], {}
    for i, text in enumerate(("Kho cần giữ khô.", "Kho cần giữ khô. Kiểm tra nhiệt độ."), 1):
        work = {"work_id": f"book-{i}", "title": f"Sách {i}", "edition": "v1",
                "source_url": f"local:fixture-{i}", "rights_basis": "authored fixture"}
        chapters = [BookChapter("a", "Kho", text)]
        report = generate_candidates(chapters, lambda r, c: json.dumps(
            {"claims": [{"text": "Kho cần giữ khô.", "evidence": [1]}]}, ensure_ascii=False),
            len, generator_id="synthetic")
        frozen = prepare_claim_review(chapters, report, work)
        entries.append({"work": work, "chapters": chapters, "report": report})
        reviews[work["work_id"]] = [{"reviewer_id": n, "bundle_digest": frozen["digest"],
                                     "labels": {"C1.K1": "supported"}} for n in ("a", "b")]
    topics = ["Bảo quản", "Vận hành"]
    pairs = [{"left": "W1.C1.K1", "right": "W2.C1.K1"}]
    bundle = prepare_cross_book_relations(entries, topics, pairs)
    topic_reviews = [{"reviewer_id": n, "bundle_digest": bundle["topic_bundle"]["digest"],
                      "labels": {"W1.C1.K1": "T1", "W2.C1.K1": "T1"}} for n in ("c", "d")]
    relations = [{"reviewer_id": n, "bundle_digest": bundle["digest"],
                  "labels": {"R1": "agreement"}} for n in ("e", "f")]
    return entries, topics, pairs, reviews, topic_reviews, relations


def test_reviewed_relation_exact_sources_and_no_promotion():
    args = fixture()
    result = compare_cross_book_relations(*args)
    assert result["edges"] == [{"id": "R1", "left": "W1.C1.K1", "right": "W2.C1.K1",
                                "topic_id": "T1", "relation": "agreement"}]
    assert result["edge_count"] == 1
    rows = result["topic_map"]["topics"][0]["claims"]
    for entry, row in zip(args[0], rows, strict=True):
        e = row["evidence"][0]
        assert e["text"] == entry["chapters"][0].text[e["start"]:e["end"]]
    assert not result["semantic_verified"] and not result["production_approved"]
    assert not result["all_possible_pairs_reviewed"]
    assert result == compare_cross_book_relations(*args)


@pytest.mark.parametrize("damage,status", [("excluded", "endpoint_not_included"),
                                            ("different_topic", "different_reviewed_topics"),
                                            ("disagreement", "unresolved_relation"),
                                            ("none", "no_relation_declared")])
def test_omitted_relations_accounted(damage, status):
    args = fixture()
    if damage == "excluded":
        args[3]["book-2"][1]["labels"]["C1.K1"] = "uncertain"
    elif damage == "different_topic":
        for row in args[4]:
            row["labels"]["W2.C1.K1"] = "T2"
    elif damage == "disagreement":
        args[5][1]["labels"]["R1"] = "contradiction"
    else:
        for row in args[5]:
            row["labels"]["R1"] = "none"
    result = compare_cross_book_relations(*args)
    assert result["edge_count"] == 0
    assert result["pair_status_counts"][status] == 1


@pytest.mark.parametrize("damage", ["same_work", "reverse_duplicate", "unknown"])
def test_bad_pair_proposals(damage):
    entries, topics, pairs, *_ = fixture()
    if damage == "same_work":
        pairs[0]["right"] = pairs[0]["left"]
    elif damage == "reverse_duplicate":
        pairs.append({"left": pairs[0]["right"], "right": pairs[0]["left"]})
    else:
        pairs[0]["right"] = "W9.C1.K1"
    with pytest.raises(ValueError):
        prepare_cross_book_relations(entries, topics, pairs)


@pytest.mark.parametrize("damage", ["stale", "same_reader", "missing", "invalid"])
def test_relation_labels_preflight(monkeypatch, damage):
    args = fixture()
    if damage == "stale":
        args[5][0]["bundle_digest"] = "old"
    elif damage == "same_reader":
        args[5][1]["reviewer_id"] = "Ｅ"
    elif damage == "missing":
        args[5][0]["labels"].clear()
    else:
        args[5][0]["labels"]["R1"] = "proves"
    monkeypatch.setattr("src.books.cross_book_relations.compare_reviewed_works",
                        lambda *a, **k: pytest.fail("Comparison before preflight"))
    with pytest.raises(ValueError):
        compare_cross_book_relations(*args)


def test_private_cli_roundtrip(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, topics, pairs, claims, topic, relations = fixture()
    def save(name, value):
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(value, default=lambda x: asdict(x) if is_dataclass(x) else None),
                        encoding="utf-8")
        return str(path)
    source = save("source", {"works": entries, "topics": topics, "pairs": pairs})
    out = tmp_path / "out.json"
    args = ["compare", "--input", source, "--claim-reviews", save("claims", claims)]
    for name, row in zip(("topic-a", "topic-b", "relation-a", "relation-b"),
                         topic + relations, strict=True):
        args += ["--" + name, save(name, row)]
    args += ["--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["edge_count"] == 1
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
