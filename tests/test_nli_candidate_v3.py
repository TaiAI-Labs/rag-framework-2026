import pytest

from scripts.benchmark_nli_candidate_v3 import OLD, V3, read_cases, validate_split


def test_v3_split_disjoint_and_balanced():
    cases = read_cases(V3)
    previous = [row for path in OLD for row in read_cases(path)]
    validate_split(cases, previous)


@pytest.mark.parametrize("field", ["id", "domain", "premise", "hypothesis"])
def test_v3_rejects_overlap(field):
    cases = read_cases(V3)
    previous = [{key: cases[0][key] if key == field else "old-only"
                 for key in ("id", "domain", "premise", "hypothesis")}]
    with pytest.raises(ValueError, match="overlaps"):
        validate_split(cases, previous)
