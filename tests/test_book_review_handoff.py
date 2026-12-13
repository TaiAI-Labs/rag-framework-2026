from dataclasses import asdict
import json

import pytest

from scripts.book_real_suite import main
from src.books.review_handoff import (assemble_reviewer_files, reviewer_template,
                                      prepare_compression_handoff, export_compression_review)
from tests.test_book_real_suite import fixture
from tests.test_private_output import assert_private


def completed(entries, envelope):
    files = [reviewer_template(entries, name) for name in ("a", "b")]
    for i, submission in enumerate(files):
        for row, gold in zip(submission["reviews"], envelope["reviews"], strict=True):
            row["review"]["labels"] = dict(gold["reviews"][i]["labels"])
    return files


def test_blank_template_is_blind_and_cannot_be_scored():
    entries, suite, _ = fixture()
    a, b = [reviewer_template(entries, name) for name in ("a", "b")]
    assert a["suite_digest"] == suite["digest"]
    assert len(a["reviews"]) == 3
    assert sum(len(row["review"]["labels"]) for row in a["reviews"]) == 36
    assert all(v == "" for row in a["reviews"] for v in row["review"]["labels"].values())
    assert "Chiếc bút" not in json.dumps(a, ensure_ascii=False)
    with pytest.raises(ValueError):
        assemble_reviewer_files(entries, a, b)


def test_complete_reviews_roundtrip():
    entries, _, expected = fixture()
    a, b = completed(entries, expected)
    b["reviews"].reverse()
    assert assemble_reviewer_files(entries, a, b) == expected


@pytest.mark.parametrize("damage", ["stale", "missing", "duplicate", "same", "mixed", "extra"])
def test_invalid_submission_rejected(damage):
    entries, _, envelope = fixture()
    a, b = completed(entries, envelope)
    if damage == "stale":
        b["suite_digest"] = "old"
    elif damage == "missing":
        b["reviews"][0]["review"]["labels"].pop("C1.S1")
    elif damage == "duplicate":
        b["reviews"][0] = b["reviews"][1]
    elif damage == "same":
        for row in b["reviews"]:
            row["review"]["reviewer_id"] = "Ａ"
    elif damage == "mixed":
        b["reviews"][0]["review"]["reviewer_id"] = "c"
    else:
        b["reviews"][0]["review"]["labels"]["C99.S1"] = "other"
    with pytest.raises(ValueError):
        assemble_reviewer_files(entries, a, b)


def test_cli_private_templates_and_assembly(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, _, expected = fixture()
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"works": [{**row, "chapters": [asdict(c) for c in row["chapters"]]}
                                            for row in entries]}), encoding="utf-8")
    a, b = [tmp_path / f"{name}.json" for name in ("a", "b")]
    for name, path in zip(("a", "b"), (a, b), strict=True):
        main(["template", "--input", str(source), "--reviewer-id", name, "--out", str(path)])
        assert_private(path)
    for path, submission in zip((a, b), completed(entries, expected), strict=True):
        path.write_text(json.dumps(submission), encoding="utf-8")
    out = tmp_path / "reviews.json"
    args = ["assemble", "--input", str(source), "--review-a", str(a), "--review-b", str(b),
            "--out", str(out)]
    main(args)
    assert json.loads(out.read_text()) == expected
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)



def test_compression_handoff_preserves_actual_declared_labels():
    from src.books.compression_review import preflight_compression_reviews

    entries, suite, envelope = fixture()
    plan = prepare_compression_handoff(entries)
    assert plan["suite_digest"] == suite["digest"]
    assert "Chiếc bút" not in json.dumps(plan, ensure_ascii=False)
    a, b = completed(entries, envelope)
    b["reviews"][0]["review"]["labels"]["C1.S1"] = "uncertain"
    result = [export_compression_review(entries, a, b, plan, "fixture-1", reader)
              for reader in ("a", "b")]
    assert result[0]["labels"] == a["reviews"][0]["review"]["labels"]
    assert result[1]["labels"] == b["reviews"][0]["review"]["labels"]
    assert result[0]["bundle_digest"] != a["reviews"][0]["review"]["bundle_digest"]
    assert result[0]["bundle_digest"] == plan["works"][0]["compression_bundle_digest"]
    pre = preflight_compression_reviews(entries[0]["chapters"], entries[0]["work"], result)
    assert pre["unresolved"] == 1 and not pre["production_approved"]


@pytest.mark.parametrize("damage", ["plan", "edition", "late_missing", "same_reader", "unknown_work"])
def test_compression_export_rejects_invalid_full_suite(damage):
    entries, _, envelope = fixture()
    plan = prepare_compression_handoff(entries)
    a, b = completed(entries, envelope)
    work_id = "fixture-1"
    if damage == "plan":
        plan["works"][0]["selection_cap"] = 2
    elif damage == "edition":
        entries[2]["work"]["edition"] = "changed"
    elif damage == "late_missing":
        b["reviews"][-1]["review"]["labels"].pop("C2.S6")
    elif damage == "same_reader":
        for row in b["reviews"]:
            row["review"]["reviewer_id"] = "Ａ"
    else:
        work_id = "unknown"
    with pytest.raises(ValueError):
        export_compression_review(entries, a, b, plan, work_id, "a")


def test_private_compression_export_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    entries, _, envelope = fixture()
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"works": [{**row, "chapters": [asdict(c) for c in row["chapters"]]}
                                            for row in entries]}), encoding="utf-8")
    plan, a, b, out = (tmp_path / n for n in ("plan.json", "a.json", "b.json", "out.json"))
    main(["compression-plan", "--input", str(source), "--out", str(plan)])
    for target, review in zip((a, b), completed(entries, envelope), strict=True):
        target.write_text(json.dumps(review), encoding="utf-8")
    args = ["compression-export", "--input", str(source), "--plan", str(plan),
            "--review-a", str(a), "--review-b", str(b), "--work-id", "fixture-1",
            "--reader", "a", "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["bundle_digest"] == json.loads(plan.read_text())["works"][0]["compression_bundle_digest"]
    assert_private(out)
    assert "Chiếc bút" not in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
