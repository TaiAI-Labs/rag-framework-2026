import json
from dataclasses import asdict

import pytest

from scripts.book_budget_review import main
from src.books.budget_review import prepare_budget_review, compare_budget_review
from tests.test_book_compression_review import WORK, source


def labels(chapters, **options):
    bundle = prepare_budget_review(chapters, WORK, **options)
    ids = [s["id"] for c in bundle["source"]["chapters"] for s in c["sentences"]]
    values = {key: "important" if i % 2 == 0 else "other" for i, key in enumerate(ids)}
    return [{"reviewer_id": name, "bundle_digest": bundle["digest"], "labels": dict(values)}
            for name in ("a", "b")]


def counter(text):
    return len(text.encode("utf-8"))


def test_review_budget_bounds_and_blocked_recall():
    chapters = source()
    result = compare_budget_review(chapters, WORK, labels(chapters), counter)
    assert len(result["results"]) == 6
    assert result["quarantined_important_ids"] == ["C1.S3"]
    assert result["agreed_important"] == 3
    assert result["unit_id"] == "utf8-bytes-v1"
    assert not result["production_approved"] and not result["semantic_verified"]
    for row in result["results"]:
        assert row["valid_windows"] + len(row["abstained_windows"]) == result["window_count"]
        assert row["output_units"] <= row["cap"] * row["valid_windows"]
        assert "C1.S3" in row["missed_important_ids"]
        assert row["recall"] <= 2/3
        assert row["selected"] == row["important_hits"] + row["other_hits"] + row["unresolved_selected"]


def test_all_budget_abstentions_are_reported():
    chapters = source()
    result = compare_budget_review(chapters, WORK, labels(chapters), lambda _: 1025)
    assert all(row["valid_windows"] == 0 and row["recall"] == 0
               and row["abstained_windows"] == ["C1.S1"] for row in result["results"])


@pytest.mark.parametrize("damage", ["stale", "missing", "same", "unit"])
def test_invalid_reviews_fail_before_counter(damage):
    chapters = source()
    reviews = labels(chapters)
    options = {}
    if damage == "stale":
        reviews[0]["bundle_digest"] = "0" * 64
    elif damage == "missing":
        reviews[0]["labels"].pop("C1.S1")
    elif damage == "same":
        reviews[1]["reviewer_id"] = "Ａ"
    else:
        options["unit_id"] = "different-counter"

    def forbidden(_):
        pytest.fail("Counter must not run")

    with pytest.raises(ValueError):
        compare_budget_review(chapters, WORK, reviews, forbidden, **options)


def test_invalid_counter_is_not_budget_abstention():
    chapters = source()
    with pytest.raises(ValueError, match="unit count"):
        compare_budget_review(chapters, WORK, labels(chapters), lambda _: 0)


def test_local_cli_private_prepare_compare(tmp_path, capsys):
    chapters = source()
    input_path = tmp_path / "source.json"
    input_path.write_text(json.dumps({"work": WORK, "chapters": [asdict(c) for c in chapters]}),
                          encoding="utf-8")
    bundle_path = tmp_path / "bundle.json"
    main(["prepare", "--input", str(input_path), "--out", str(bundle_path)])
    assert json.loads(bundle_path.read_text(encoding="utf-8"))["schema"] == "book-budget-review-v1"
    paths = [tmp_path / name for name in ("a.json", "b.json")]
    for path, review in zip(paths, labels(chapters), strict=True):
        path.write_text(json.dumps(review), encoding="utf-8")
    out = tmp_path / "result.json"
    args = ["compare", "--input", str(input_path), "--out", str(out),
            "--review-a", str(paths[0]), "--review-b", str(paths[1])]
    main(args)
    assert len(json.loads(out.read_text(encoding="utf-8"))["results"]) == 6
    assert "Sách cần" not in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        main(args)
