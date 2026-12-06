from dataclasses import asdict, is_dataclass
import json

import pytest

from scripts.book_cross_book_review import main
from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.cross_book_review import compare_reviewed_works, prepare_cross_book_review
from src.core.book_intelligence import BookChapter


TOPICS = ["Bảo quản", "Vận hành"]


def fixture():
    entries, reviews = [], {}
    for i in (1, 2):
        work = {"work_id": f"book-{i}", "title": f"Sách {i}", "edition": "v1",
                "source_url": f"local:fixture-{i}", "rights_basis": "authored fixture"}
        text = f"Sách {i} cần giữ khô."
        chapters = [BookChapter("a", "Sách", text)]
        report = generate_candidates(chapters, lambda r, c: json.dumps(
            {"claims": [{"text": text, "evidence": [1]}]}, ensure_ascii=False),
            len, generator_id="synthetic")
        bundle = prepare_claim_review(chapters, report, work)
        entries.append({"chapters": chapters, "report": report, "work": work})
        reviews[work["work_id"]] = [
            {"reviewer_id": n, "bundle_digest": bundle["digest"], "labels": {"C1.K1": "supported"}}
            for n in ("a", "b")]
    frozen = prepare_cross_book_review(entries, TOPICS)
    labels = [{"reviewer_id": n, "bundle_digest": frozen["digest"],
               "labels": {"W1.C1.K1": "T1", "W2.C1.K1": "T1"}} for n in ("c", "d")]
    return entries, reviews, labels


def test_exact_namespaced_citations_and_no_inferred_relation():
    entries, reviews, labels = fixture()
    result = compare_reviewed_works(entries, TOPICS, reviews, labels)
    rows = result["topics"][0]["claims"]
    assert result["included_claims"] == 2
    assert result["topics"][0]["participating_works"] == ["W1", "W2"]
    assert result["topics"][1]["status"] == "none_selected"
    for entry, row in zip(entries, rows, strict=True):
        assert row["work_id"] == entry["work"]["work_id"]
        e = row["evidence"][0]
        assert e["text"] == entry["chapters"][0].text[e["start"]:e["end"]]
    assert not result["semantic_verified"] and not result["production_approved"]


def test_unresolved_or_excluded_never_reappears():
    entries, reviews, labels = fixture()
    reviews["book-1"][1]["labels"]["C1.K1"] = "uncertain"
    labels[1]["labels"]["W2.C1.K1"] = "T2"
    result = compare_reviewed_works(entries, TOPICS, reviews, labels)
    assert result["included_claims"] == 0
    assert result["ledger"] == [{"id": "W1.C1.K1", "status": "risk_or_review_excluded"},
                                {"id": "W2.C1.K1", "status": "topic_unresolved"}]


@pytest.mark.parametrize("damage", ["stale", "missing", "same", "invalid", "extra"])
def test_invalid_topic_declarations_fail_closed(damage):
    entries, reviews, labels = fixture()
    if damage == "stale":
        labels[0]["bundle_digest"] = "old"
    elif damage == "missing":
        labels[0]["labels"].pop("W2.C1.K1")
    elif damage == "same":
        labels[1]["reviewer_id"] = "Ｃ"
    elif damage == "invalid":
        labels[0]["labels"]["W2.C1.K1"] = "agrees"
    else:
        labels[0]["labels"]["W3.C1.K1"] = "T1"
    with pytest.raises(ValueError):
        compare_reviewed_works(entries, TOPICS, reviews, labels)


@pytest.mark.parametrize("damage", ["work", "topic", "budget"])
def test_invalid_suite(damage):
    entries, _, _ = fixture()
    topics = TOPICS if damage != "topic" else ["A", "Ａ"]
    if damage == "work":
        entries[1]["work"]["work_id"] = "BOOK-1"
    with pytest.raises(ValueError):
        prepare_cross_book_review(entries, topics,
                                  profile="comprehensive" if damage == "budget" else "standard")


def test_missing_claim_reviews_rejected_before_assembly(monkeypatch):
    entries, reviews, labels = fixture()
    reviews.pop("book-2")
    monkeypatch.setattr("src.books.cross_book_review.build_multilevel_summary",
                        lambda *a, **k: pytest.fail("Assembly before preflight"))
    with pytest.raises(ValueError):
        compare_reviewed_works(entries, TOPICS, reviews, labels)


def test_private_cli_roundtrip(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, reviews, labels = fixture()
    paths = [tmp_path / n for n in ("source.json", "claims.json", "a.json", "b.json")]
    for path, value in zip(paths, [{"works": entries, "topics": TOPICS}, reviews, *labels], strict=True):
        path.write_text(json.dumps(value, default=lambda x: asdict(x) if is_dataclass(x) else None),
                        encoding="utf-8")
    out = tmp_path / "map.json"
    args = ["compare", "--input", str(paths[0]), "--claim-reviews", str(paths[1]),
            "--topic-a", str(paths[2]), "--topic-b", str(paths[3]), "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["included_claims"] == 2
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
