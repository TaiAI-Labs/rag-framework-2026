from dataclasses import asdict
import json

import pytest

from scripts.book_real_suite import main
from src.books.review_handoff import assemble_reviewer_files, reviewer_template
from tests.test_book_real_suite import fixture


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
        assert path.stat().st_mode & 0o077 == 0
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


def test_export_compression_review_preserves_exact_labels_and_binding():
    from src.books.review_handoff import export_compression_review
    from src.books.compression_review import prepare_compression_review, preflight_compression_reviews

    entries, _, envelope = fixture()
    a, b = completed(entries, envelope)
    entry = entries[0]
    work_id = entry["work"]["work_id"]
    bundle = prepare_compression_review(entry["chapters"], entry["work"])
    original = json.dumps([a, b], sort_keys=True)
    exported = [export_compression_review(entries, a, b, work_id, reader) for reader in ("a", "b")]
    for review, expected in zip(exported, envelope["reviews"][0]["reviews"], strict=True):
        assert review["labels"] == expected["labels"]
        assert review["reviewer_id"] == expected["reviewer_id"]
        assert review["bundle_digest"] == bundle["digest"]
    assert json.dumps([a, b], sort_keys=True) == original
    assert preflight_compression_reviews(entry["chapters"], entry["work"], exported)["planned_pairs"] == 12


@pytest.mark.parametrize("damage", ["edition", "missing_other_work", "unknown_work", "same_reader"])
def test_export_compression_rejects_invalid_suite(damage):
    from src.books.review_handoff import export_compression_review

    entries, _, envelope = fixture()
    a, b = completed(entries, envelope)
    work_id = entries[0]["work"]["work_id"]
    if damage == "edition":
        entries[0]["work"]["edition"] = "changed"
    elif damage == "missing_other_work":
        b["reviews"][-1]["review"]["labels"].pop("C2.S6")
    elif damage == "unknown_work":
        work_id = "missing"
    else:
        for row in b["reviews"]:
            row["review"]["reviewer_id"] = "Ａ"
    with pytest.raises(ValueError):
        export_compression_review(entries, a, b, work_id, "a")
