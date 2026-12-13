from dataclasses import asdict
import json

import pytest

from scripts.book_multilevel_summary import main
from src.books.abstractive import generate_candidates
from src.books.claim_review_protocol import prepare_claim_review
from src.books.multilevel_summary import build_multilevel_summary
from src.core.book_intelligence import BookChapter


WORK = {"work_id": "fixture", "title": "Sách", "edition": "v1",
        "source_url": "local:fixture", "rights_basis": "authored fixture"}


def fixture():
    sentences = [" ".join([term] * 60) + "." for term in ("nước", "sách", "cây")]
    chapters = [BookChapter("a", "Sách", " ".join(sentences))]
    def fake(request, cap):
        return json.dumps({"claims": [{"text": s, "evidence": [i]}
                                     for i, s in enumerate(sentences, 1)]}, ensure_ascii=False)
    report = generate_candidates(chapters, fake, len, generator_id="synthetic",
                                 max_output_units=4096)
    bundle = prepare_claim_review(chapters, report, WORK)
    reviews = [{"reviewer_id": name, "bundle_digest": bundle["digest"],
                "labels": dict.fromkeys(("C1.K1", "C1.K2", "C1.K3"), "supported")}
               for name in ("reader-a", "reader-b")]
    return chapters, report, reviews


def test_nested_profiles_exact_citations_and_budget():
    chapters, report, reviews = fixture()
    result = build_multilevel_summary(chapters, report, WORK, reviews)
    profiles = result["profiles"]
    assert [p["word_cap"] for p in profiles] == [100, 500, 2000, 5000, 20000]
    assert [p["selected_claims"] for p in profiles] == [1, 3, 3, 3, 3]
    assert profiles[0]["word_count"] == 60
    assert profiles[-1]["word_count"] == 180
    assert profiles[0]["chapters"][0]["claims"] == profiles[-1]["chapters"][0]["claims"][:1]
    assert all(set(a["selected_ids"]) <= set(b["selected_ids"])
               for a, b in zip(profiles, profiles[1:]))
    for p in profiles:
        assert p["word_count"] <= p["word_cap"]
        assert p["selected_claims"] + len(p["budget_omitted_ids"]) == 3
        for c in p["chapters"]:
            for claim in c["claims"]:
                for e in claim["evidence"]:
                    assert e["text"] == chapters[0].text[e["start"]:e["end"]]
    assert not result["semantic_verified"] and not result["production_approved"]
    assert not result["summary_complete"]
    assert result == build_multilevel_summary(chapters, report, WORK, reviews)


def test_disputed_claim_never_reappears():
    chapters, report, reviews = fixture()
    reviews[1]["labels"]["C1.K1"] = "uncertain"
    result = build_multilevel_summary(chapters, report, WORK, reviews)
    assert [r["id"] for r in result["excluded_claims"]] == ["C1.K1"]
    assert all("C1.K1" not in p["selected_ids"] for p in result["profiles"])
    assert result["profiles"][-1]["selected_claims"] == 2


def test_all_excluded_returns_audited_empty_profiles():
    chapters, report, reviews = fixture()
    reviews[1]["labels"] = dict.fromkeys(reviews[1]["labels"], "uncertain")
    result = build_multilevel_summary(chapters, report, WORK, reviews)
    assert result["pool_claims"] == 0 and len(result["excluded_claims"]) == 3
    assert all(p["selected_claims"] == 0 and p["omitted_chapters"] == ["a"]
               for p in result["profiles"])


def test_fidelity_policy_preserves_risk_exclusions():
    chapters = [BookChapter("a", "Sách", "Dùng 5 lít. Giữ sách khô.")]
    report = generate_candidates(chapters, lambda r, c: json.dumps({"claims": [
        {"text": "Dùng 5 kg.", "evidence": [1]},
        {"text": "Giữ sách khô.", "evidence": [2]}]}, ensure_ascii=False),
        len, generator_id="synthetic")
    bundle = prepare_claim_review(chapters, report, WORK)
    reviews = [{"reviewer_id": n, "bundle_digest": bundle["digest"],
                "labels": dict.fromkeys(("C1.K1", "C1.K2"), "supported")} for n in ("a", "b")]
    result = build_multilevel_summary(chapters, report, WORK, reviews, risk_policy="fidelity_v3")
    assert result["fidelity_audit_digest"]
    assert result["profiles"][-1]["selected_ids"] == ["C1.K2"]
    assert result["excluded_claims"][0]["id"] == "C1.K1"


@pytest.mark.parametrize("damage", ["edition", "labels", "policy"])
def test_invalid_review_or_policy_rejected(damage):
    chapters, report, reviews = fixture()
    work = dict(WORK, edition="v2") if damage == "edition" else WORK
    if damage == "labels":
        reviews[0]["labels"].pop("C1.K1")
    with pytest.raises(ValueError):
        build_multilevel_summary(chapters, report, work, reviews,
                                 risk_policy="allow_all" if damage == "policy" else "baseline")


def test_private_cli(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    chapters, report, reviews = fixture()
    source = tmp_path / "source.json"
    payload = dict(report)
    payload["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]} for w in report["windows"]]
    source.write_text(json.dumps({"work": WORK, "chapters": [asdict(c) for c in chapters],
                                  "report": payload}), encoding="utf-8")
    a, b, out = [tmp_path / name for name in ("a.json", "b.json", "out.json")]
    for path, review in zip((a, b), reviews):
        path.write_text(json.dumps(review), encoding="utf-8")
    args = ["--input", str(source), "--review-a", str(a), "--review-b", str(b), "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["nested_profiles"]
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
