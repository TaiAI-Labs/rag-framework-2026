from dataclasses import asdict
import json

import pytest

from scripts.book_real_suite import main
from src.books.real_book_suite import (
    _conservative_metrics, evaluate_real_book_suite, prepare_real_book_suite,
)
from src.core.book_intelligence import BookChapter


def fixture():
    entries = []
    for i, genre in enumerate(("fiction", "history", "science"), 1):
        work = {"work_id": f"fixture-{i}", "title": f"Sách thử {i}", "edition": "v1",
                "source_url": f"local:fixture-{i}", "rights_basis": "authored synthetic fixture"}
        chapters = []
        for j in (1, 2):
            text = (f"Chủ đề {i} phần {j} cần nghiên cứu. Nước sạch rất quan trọng. "
                    "Nhóm kiểm tra nguồn nước. Mọi người ghi lại kết quả. "
                    "Chiếc bút màu xanh. Cửa sổ được mở.")
            chapters.append(BookChapter(f"c{j}", "Nguồn nước", text))
        entries.append({"genre": genre, "work": work, "chapters": chapters})
    suite = prepare_real_book_suite(entries)
    rows = []
    for record in suite["works"]:
        bundle = record["bundle"]
        labels = {s["id"]: ("important" if s["id"].endswith((".S1", ".S2")) else "other")
                  for c in bundle["chapters"] for s in c["sentences"]}
        rows.append({"work_id": bundle["work"]["work_id"], "reviews": [
            {"reviewer_id": n, "bundle_digest": bundle["digest"], "labels": dict(labels)}
            for n in ("a", "b")]})
    return entries, suite, {"suite_digest": suite["digest"], "reviews": rows}


def test_frozen_rubric_and_coverage():
    entries, suite, _ = fixture()
    assert suite["counts"]["works"] == 3
    assert suite["counts"]["chapters"] == 6
    assert suite["counts"]["sentences"] == 36
    assert suite["rubric"]["sections_per_chapter"] == 4
    assert suite == prepare_real_book_suite(entries)
    assert all("predictions" not in row for row in suite["works"])


def test_suite_metrics_and_gate_do_not_claim_production():
    entries, suite, envelope = fixture()
    result = evaluate_real_book_suite(entries, envelope)
    assert result["suite_digest"] == suite["digest"]
    assert result["label_totals"] == {"agreed_important": 12, "agreed_other": 24, "unresolved": 0}
    assert len(result["works"]) == 3
    assert result["gates"]["minimum_agreed_important"]
    assert not result["declared_review_quality_gate_passed"]
    for key in ("real_book_provenance_verified", "reviewer_independence_verified",
                "source_rights_verified", "semantic_verified", "production_approved"):
        assert not result[key]
    assert "Chiếc bút" not in json.dumps(result, ensure_ascii=False)
    assert result == evaluate_real_book_suite(entries, envelope)


def test_unresolved_selected_penalizes_conservative_precision():
    row = {"true_positive": 3, "false_positive": 0, "false_negative": 1,
           "selected": 4, "unresolved_selected": 1, "precision_resolved": 1.0}
    result = _conservative_metrics(row)
    assert result["precision_conservative"] == 0.75
    assert result["recall"] == 0.75
    assert result["f1_conservative"] == 0.75


@pytest.mark.parametrize("damage", ["too_few", "one_genre", "duplicate_work", "duplicate_source"])
def test_invalid_suite_design_rejected(damage):
    entries, _, _ = fixture()
    if damage == "too_few":
        entries.pop()
    elif damage == "one_genre":
        for row in entries:
            row["genre"] = "fiction"
    elif damage == "duplicate_work":
        entries[1]["work"]["work_id"] = "FIXTURE-1"
    else:
        entries[1]["chapters"][0] = entries[0]["chapters"][0]
    with pytest.raises(ValueError):
        prepare_real_book_suite(entries)


@pytest.mark.parametrize("damage", ["stale", "missing_work", "missing_label", "same_reader"])
def test_review_preflight_rejects_before_selection(monkeypatch, damage):
    entries, _, envelope = fixture()
    if damage == "stale":
        envelope["suite_digest"] = "old"
    elif damage == "missing_work":
        envelope["reviews"].pop()
    elif damage == "missing_label":
        envelope["reviews"][-1]["reviews"][1]["labels"].pop("C2.S6")
    else:
        envelope["reviews"][-1]["reviews"][1]["reviewer_id"] = "Ａ"
    monkeypatch.setattr("src.books.real_book_suite.evaluate_review",
                        lambda *a, **kw: pytest.fail("selection before preflight"))
    with pytest.raises(ValueError):
        evaluate_real_book_suite(entries, envelope)


def test_changed_edition_invalidates_suite():
    entries, _, envelope = fixture()
    entries[0]["work"]["edition"] = "v2"
    with pytest.raises(ValueError, match="Stale"):
        evaluate_real_book_suite(entries, envelope)


@pytest.mark.parametrize("reader", ["third", "a\u200b", "\u200b", "b\nsecond", "a\u2066"])
def test_score_checks_both_reader_declarations_across_all_works(monkeypatch, reader):
    entries, _, envelope = fixture()
    envelope["reviews"][-1]["reviews"][1]["reviewer_id"] = reader
    monkeypatch.setattr("src.books.real_book_suite.evaluate_review",
                        lambda *a, **kw: pytest.fail("selector ran on mismatched reviewers"))
    with pytest.raises(ValueError, match="reviewer"):
        evaluate_real_book_suite(entries, envelope)


def test_pair_order_is_irrelevant_and_compatible_aliases_are_normalized():
    entries, _, envelope = fixture()
    original = evaluate_real_book_suite(entries, envelope)
    envelope["reviews"][1]["reviews"].reverse()
    envelope["reviews"][2]["reviews"][0]["reviewer_id"] = "Ａ"
    result = evaluate_real_book_suite(entries, envelope)
    assert result["works"] == original["works"]
    assert result["review_digest"] != original["review_digest"]


def test_private_cli_roundtrip_and_ci_block(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, suite, envelope = fixture()
    path = tmp_path / "input.json"
    path.write_text(json.dumps({"works": [{**row, "chapters": [asdict(c) for c in row["chapters"]]}
                                          for row in entries]}), encoding="utf-8")
    bundle = tmp_path / "bundle.json"
    main(["prepare", "--input", str(path), "--out", str(bundle)])
    assert json.loads(bundle.read_text()) == suite
    labels = tmp_path / "reviews.json"
    labels.write_text(json.dumps(envelope), encoding="utf-8")
    out = tmp_path / "metrics.json"
    args = ["score", "--input", str(path), "--reviews", str(labels), "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["suite_digest"] == suite["digest"]
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
