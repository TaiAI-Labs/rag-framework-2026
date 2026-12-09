from dataclasses import asdict
import json

import pytest

from scripts.book_critical_review import main
from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.critical_review import assemble_critical_review, prepare_critical_review
from src.core.book_intelligence import BookChapter


WORK = {"work_id": "fixture", "title": "Sách", "edition": "v1",
        "source_url": "local:fixture", "rights_basis": "authored fixture"}


def fixture():
    sentences = ["Cần bảo vệ nguồn nước.", "Nhóm khảo sát ghi nhận kết quả.",
                 "Dữ liệu chỉ gồm một mùa.", "Có thể mở rộng khảo sát."]
    chapters = [BookChapter("a", "Nước", " ".join(sentences))]
    def fake(request, cap):
        return json.dumps({"claims": [{"text": text, "evidence": [i]}
                                     for i, text in enumerate(sentences, 1)]}, ensure_ascii=False)
    report = generate_candidates(chapters, fake, len, generator_id="synthetic")
    claim = prepare_claim_review(chapters, report, WORK)
    ids = [f"C1.K{i}" for i in range(1, 5)]
    claim_reviews = [{"reviewer_id": n, "bundle_digest": claim["digest"],
                      "labels": dict(zip(ids, ("supported", "supported", "supported", "uncertain")))}
                     for n in ("a", "b")]
    bundle = prepare_critical_review(chapters, report, WORK)
    roles = [{"reviewer_id": n, "bundle_digest": bundle["digest"],
              "labels": dict(zip(ids, ("thesis", "evidence", "source_stated_limitation", "argument")))}
             for n in ("c", "d")]
    return chapters, report, claim_reviews, roles


def test_outline_retains_exact_claims_and_citations():
    chapters, report, reviews, roles = fixture()
    result = assemble_critical_review(chapters, report, WORK, reviews, roles)
    by_role = {s["role"]: s for s in result["sections"]}
    assert result["included_claims"] == 3
    assert result["risk_policy"] == "fidelity_v3"
    assert by_role["thesis"]["claims"][0]["id"] == "C1.K1"
    assert by_role["source_stated_limitation"]["claims"][0]["text"] == "Dữ liệu chỉ gồm một mùa."
    assert by_role["argument"]["excluded_ids"] == ["C1.K4"]
    assert by_role["counterargument"]["status"] == "not_observed_in_agreed_roles"
    for section in result["sections"]:
        for row in section["claims"]:
            for e in row["evidence"]:
                assert e["text"] == chapters[0].text[e["start"]:e["end"]]
    assert not result["semantic_verified"] and not result["production_approved"]
    assert result == assemble_critical_review(chapters, report, WORK, reviews, roles)


def test_role_disagreement_never_creates_new_claim():
    chapters, report, reviews, roles = fixture()
    roles[1]["labels"]["C1.K3"] = "counterargument"
    result = assemble_critical_review(chapters, report, WORK, reviews, roles)
    assert result["role_unresolved_selected_ids"] == ["C1.K3"]
    assert result["included_claims"] == 2
    assert all(c["id"] != "C1.K3" for s in result["sections"] for c in s["claims"])


def test_all_claims_excluded_preserves_role_denominator():
    chapters, report, reviews, roles = fixture()
    reviews[1]["labels"] = dict.fromkeys(reviews[1]["labels"], "uncertain")
    result = assemble_critical_review(chapters, report, WORK, reviews, roles)
    assert result["included_claims"] == 0
    assert result["agreed_roles"] == 4
    assert len(result["risk_or_review_excluded_claims"]) == 4


@pytest.mark.parametrize("damage", ["stale", "missing", "unknown_role", "same_reader", "extra"])
def test_invalid_role_review_fails_closed(damage):
    chapters, report, reviews, roles = fixture()
    if damage == "stale":
        roles[0]["bundle_digest"] = "old"
    elif damage == "missing":
        roles[0]["labels"].pop("C1.K1")
    elif damage == "unknown_role":
        roles[0]["labels"]["C1.K1"] = "fabricated_criticism"
    elif damage == "same_reader":
        roles[1]["reviewer_id"] = "Ｃ"
    else:
        roles[0]["labels"]["C1.K9"] = "thesis"
    with pytest.raises(ValueError):
        assemble_critical_review(chapters, report, WORK, reviews, roles)


def test_cli_prepare_assemble_and_block_ci(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    chapters, report, reviews, roles = fixture()
    source = tmp_path / "source.json"
    payload = dict(report)
    payload["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]} for w in report["windows"]]
    source.write_text(json.dumps({"work": WORK, "chapters": [asdict(c) for c in chapters],
                                  "report": payload}), encoding="utf-8")
    bundle = tmp_path / "bundle.json"
    main(["prepare", "--input", str(source), "--out", str(bundle)])
    assert json.loads(bundle.read_text())["digest"] == roles[0]["bundle_digest"]
    args = ["assemble", "--input", str(source)]
    for name, row in zip(("review-a", "review-b", "role-a", "role-b"), reviews + roles):
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(row), encoding="utf-8")
        args += ["--" + name, str(path)]
    out = tmp_path / "outline.json"
    args += ["--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["included_claims"] == 3
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
