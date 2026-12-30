from scripts.book_budget_selection_challenge import CAPS, NEW_TOPICS, run_budget_comparison
from scripts.book_selection_challenge import FRESH_TOPICS, TOPICS, fixtures


def test_new_topics_are_distinct():
    new = {chapter.key for chapter, _ in fixtures(NEW_TOPICS)}
    assert len(new) == 4
    assert new.isdisjoint(chapter.key for chapter, _ in fixtures(TOPICS + FRESH_TOPICS))


def test_matched_budget_report_coverage_and_bounds():
    def counter(text):
        return len(text.split()) + 1

    report = run_budget_comparison(counter)
    assert report["complete"]
    assert not report["production_approved"] and not report["semantic_verified"]
    assert not report["model_inference"]
    assert len(report["rows"]) == 72
    assert len(report["summaries"]) == 18
    assert all(row["attempts"] == 4 for row in report["summaries"])
    assert {row["cap"] for row in report["rows"]} == set(CAPS)
    assert all(0 < row["output_units"] <= row["cap"] and 0 <= row["hits"] <= 3
               for row in report["rows"] if row["valid"])
    assert any(row["valid"] for row in report["rows"])
    pairs = {(row["dataset"], row["id"], row["cap"]) for row in report["rows"]}
    assert len(pairs) == 36
    for key in pairs:
        rows = [row for row in report["rows"] if (row["dataset"], row["id"], row["cap"]) == key]
        assert {row["selector"] for row in rows} == {"lexical", "budgeted"}
        if rows[0]["valid"]:
            assert rows[1]["valid"]
            assert rows[0]["selected_ids"] == rows[1]["selected_ids"]
