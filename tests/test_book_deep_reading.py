from dataclasses import asdict
import json

import pytest

from scripts.book_deep_reading import main
from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.deep_reading_evidence import build_deep_reading_map
from src.books.review_protocol import prepare_review
from src.core.book_intelligence import BookChapter


WORK = {"work_id": "fixture", "title": "Sách", "edition": "v1",
        "source_url": "local:fixture", "rights_basis": "authored fixture"}


def fixture():
    sentences = [" ".join([term] * 60) + "." for term in ("nước", "sách", "cây")]
    sentences += ["Luận điểm chưa được chọn.", "Chiếc bút màu xanh."]
    chapters = [BookChapter("a", "Sách", " ".join(sentences))]
    def fake(request, cap):
        return json.dumps({"claims": [{"text": s, "evidence": [i]}
                                     for i, s in enumerate(sentences[:3], 1)]}, ensure_ascii=False)
    report = generate_candidates(chapters, fake, len, generator_id="synthetic",
                                 max_output_units=4096)
    bundle = prepare_claim_review(chapters, report, WORK)
    claim_reviews = [{"reviewer_id": n, "bundle_digest": bundle["digest"],
                      "labels": {"C1.K1": "supported", "C1.K2": "supported", "C1.K3": "uncertain"}}
                     for n in ("a", "b")]
    source = prepare_review(chapters, WORK)
    salience = [{"reviewer_id": n, "bundle_digest": source["digest"],
                 "labels": {f"C1.S{i}": "important" if i < 5 else "other" for i in range(1, 6)}}
                for n in ("c", "d")]
    return chapters, report, claim_reviews, salience


def test_omission_categories_and_monotonic_recall():
    chapters, report, reviews, salience = fixture()
    result = build_deep_reading_map(chapters, report, WORK, reviews, salience)
    quick, executive = result["profiles"][:2]
    assert quick["important_recall"] == .25
    assert executive["important_recall"] == .5
    assert quick["missed_important"] == {
        "never_cited": ["C1.S4"], "only_excluded_claims": ["C1.S3"],
        "outside_comprehensive_budget": [], "omitted_at_profile_budget": ["C1.S2"]}
    assert executive["new_important_ids"] == ["C1.S2"]
    assert [s["first_profile"] for s in result["sentences"]] == [
        "quick", "executive", None, None, None]
    assert all(p["important_recall"] <= q["important_recall"]
               for p, q in zip(result["profiles"], result["profiles"][1:]))
    assert not result["semantic_verified"] and not result["production_approved"]
    assert "Chiếc bút" not in json.dumps(result, ensure_ascii=False)
    assert result == build_deep_reading_map(chapters, report, WORK, reviews, salience)


def test_unresolved_not_credited():
    chapters, report, reviews, salience = fixture()
    salience[1]["labels"]["C1.S1"] = "uncertain"
    result = build_deep_reading_map(chapters, report, WORK, reviews, salience)
    assert result["unresolved"] == 1
    assert result["profiles"][0]["unresolved_cited"] == 1
    assert result["profiles"][0]["important_recall"] == 0


def test_all_claims_excluded_does_not_erase_denominator():
    chapters, report, reviews, salience = fixture()
    reviews[1]["labels"] = dict.fromkeys(reviews[1]["labels"], "uncertain")
    result = build_deep_reading_map(chapters, report, WORK, reviews, salience)
    assert result["agreed_important"] == 4
    assert all(p["important_recall"] == 0 for p in result["profiles"])
    assert result["profiles"][-1]["missed_important"]["only_excluded_claims"] == [
        "C1.S1", "C1.S2", "C1.S3"]


@pytest.mark.parametrize("damage", ["stale", "missing", "same_reader", "no_important"])
def test_invalid_salience_fails_closed(damage):
    chapters, report, reviews, salience = fixture()
    if damage == "stale":
        salience[0]["bundle_digest"] = "old"
    elif damage == "missing":
        salience[0]["labels"].pop("C1.S5")
    elif damage == "same_reader":
        salience[1]["reviewer_id"] = "Ｃ"
    else:
        for row in salience:
            row["labels"] = dict.fromkeys(row["labels"], "other")
    with pytest.raises(ValueError):
        build_deep_reading_map(chapters, report, WORK, reviews, salience)


def test_private_cli_roundtrip(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    chapters, report, reviews, salience = fixture()
    source = tmp_path / "source.json"
    payload = dict(report)
    payload["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]} for w in report["windows"]]
    source.write_text(json.dumps({"work": WORK, "chapters": [asdict(c) for c in chapters],
                                  "report": payload}), encoding="utf-8")
    args = ["--input", str(source)]
    for name, row in zip(("review-a", "review-b", "salience-a", "salience-b"), reviews + salience):
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(row), encoding="utf-8")
        args += ["--" + name, str(path)]
    out = tmp_path / "map.json"
    args += ["--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["agreed_important"] == 4
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
