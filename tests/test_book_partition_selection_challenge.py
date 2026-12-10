from scripts.book_budget_selection_challenge import DATASETS
from scripts.book_partition_selection_challenge import SECTION_TOPICS, run_partition_comparison
from scripts.book_selection_challenge import fixtures


def test_partition_challenge_exact_disjoint_topics():
    old = {c.key for _, topics in DATASETS for c, _ in fixtures(topics)}
    fresh = {c.key for c, _ in fixtures(SECTION_TOPICS)}
    assert len(fresh) == 4 and fresh.isdisjoint(old)


def test_partition_challenge_reports_all_matched_attempts():
    report = run_partition_comparison(lambda text: len(text.split()) + 1)
    assert report["complete"]
    assert not report["production_approved"] and not report["semantic_verified"]
    assert not report["model_inference"]
    assert len(report["rows"]) == 96
    assert len(report["summaries"]) == 24
    assert all(row["attempts"] == 4 for row in report["summaries"])
    assert {row["selector"] for row in report["rows"]} == {"budgeted", "partitioned"}
    assert all(0 < row["output_units"] <= row["cap"] and 0 <= row["hits"] <= 3
               for row in report["rows"] if row["valid"])
    assert any(row["valid"] for row in report["rows"] if row["selector"] == "partitioned")
