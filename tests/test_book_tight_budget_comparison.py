import pytest

from scripts.book_partition_selection_challenge import run_partition_comparison
from scripts.book_selection_challenge import FRESH_TOPICS, fixtures
from scripts.book_tight_budget_comparison import matched_tight_budget


def counter(text):
    return len(text.split()) + 1


def reports():
    partition = run_partition_comparison(counter)
    model_rows = []
    for chapter, _ in fixtures(FRESH_TOPICS):
        row = next(r for r in partition["rows"] if r["id"] == chapter.key
                   and r["cap"] == 64 and r["selector"] == "budgeted")
        model_rows.append({"id": chapter.key, "valid": row["valid"],
                           "model": {"selected_ids": row.get("selected_ids", []),
                                     "hits": row["hits"]}})
    return {"cases": model_rows, "complete": True, "output_cap": 64}, partition


def test_matched_report_bounds_oracle():
    model, partition = reports()
    result = matched_tight_budget(model, partition, counter)
    assert result["complete"] and result["possible_hits"] == 12
    assert result["additional_model_calls"] == 0 and not result["production_approved"]
    assert result["methods"]["model"] == result["methods"]["budgeted"]
    for row in result["cases"]:
        for method in result["methods"]:
            assert row[method]["hits"] <= row["oracle_hits"]
            assert 0 <= row[method]["units"] <= 64


@pytest.mark.parametrize("damage", ["missing", "wrong_budget", "wrong_hits", "wrong_units"])
def test_matched_report_rejects_invalid_evidence(damage):
    model, partition = reports()
    if damage == "missing":
        model["cases"].pop()
    elif damage == "wrong_budget":
        model["output_cap"] = 128
    elif damage == "wrong_hits":
        next(r for r in model["cases"] if r["valid"])["model"]["hits"] = 99
    else:
        next(r for r in partition["rows"] if r["dataset"] == "prior_fresh"
             and r["cap"] == 64 and r["valid"])["output_units"] += 1
    with pytest.raises(ValueError):
        matched_tight_budget(model, partition, counter)
