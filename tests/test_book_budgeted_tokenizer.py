from pathlib import Path

import pytest

from scripts.benchmark_book_budgeted_tokenizer import evaluate_budget, verify_tokenizer


def test_budget_comparison_with_fake_counter():
    rows = evaluate_budget(lambda text: len(text))
    assert len(rows) == 15
    assert all(r["budgeted"]["accepted"] == r["feasible"] for r in rows)
    assert any(r["budgeted"]["accepted"] and not r["lexical"]["accepted"] for r in rows)


def test_unverified_tokenizer_rejected(tmp_path):
    path = Path(tmp_path) / "tokenizer.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="Unexpected tokenizer"):
        verify_tokenizer(path)
