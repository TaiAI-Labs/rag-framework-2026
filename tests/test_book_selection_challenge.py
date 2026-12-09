import pytest

from scripts.book_selection_challenge import aggregate, fixtures, score, selection_ids
from src.books.abstractive import CandidateClaim
from src.core.book_intelligence import _spans, digest


def test_permutations_preserve_important_content():
    cases = list(fixtures())
    assert len(cases) == 4
    for a, b in ((cases[0], cases[1]), (cases[2], cases[3])):
        def important(case):
            chapter, ids = case
            spans = _spans(chapter, digest(chapter.text))
            assert len(spans) == 6
            return {spans[i-1].text for i in ids}
        assert important(a) == important(b)
        assert a[1] != b[1]


def test_exact_selection_not_paraphrase_or_duplicate():
    chapter, _ = next(fixtures())
    span = _spans(chapter, digest(chapter.text))[0]
    claim = CandidateClaim(span.text, (span,))
    assert selection_ids(chapter, [claim]) == [1]
    with pytest.raises(ValueError):
        selection_ids(chapter, [claim, claim])
    with pytest.raises(ValueError):
        selection_ids(chapter, [CandidateClaim("Changed", (span,))])


@pytest.mark.parametrize("ids", [[], [1, 1], [True], [7], [1, 2, 3, 4]])
def test_invalid_scores(ids):
    with pytest.raises(ValueError):
        score(ids, [2, 4, 6])


def test_challenge_requires_complete_and_baseline_comparison():
    rows = [{"id": c.key, "valid": True, "model": {"hits": 3},
             "first_k": {"hits": 1}, "lexical": {"hits": 2}} for c, _ in fixtures()]
    assert aggregate(rows)["passed"]
    assert not aggregate(rows[:-1])["passed"]
    rows[0]["model"]["hits"] = 1
    assert not aggregate(rows)["passed"]
    rows[0]["model"]["hits"] = 2
    for row in rows:
        row["lexical"]["hits"] = 3
    assert not aggregate(rows)["passed"]
