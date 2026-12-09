from copy import deepcopy
from types import SimpleNamespace

import pytest

from scripts.router_qa_candidate import (
    FILES, REVISION, WEIGHT, candidate_records, evaluate_reader, load_evaluation, screen,
)
from src.core.answerability_evidence_adapter import Span


def metadata():
    files = [SimpleNamespace(rfilename=name, size=10, lfs=None, blob_id="a"*40)
             for name in FILES]
    weight = next(f for f in files if f.rfilename == "model.safetensors")
    weight.lfs = SimpleNamespace(sha256=WEIGHT)
    return SimpleNamespace(sha=REVISION, siblings=files)


def test_candidate_inventory_allowlist():
    info = metadata()
    info.siblings.append(SimpleNamespace(rfilename="pytorch_model.bin", size=100))
    assert set(candidate_records(info)) == set(FILES)


@pytest.mark.parametrize("damage", ["revision", "missing", "weight", "size"])
def test_candidate_inventory_rejects_mismatch(damage):
    info = metadata()
    if damage == "revision":
        info.sha = "other"
    elif damage == "missing":
        info.siblings.pop()
    elif damage == "weight":
        next(f for f in info.siblings if f.lfs).lfs.sha256 = "b"*64
    else:
        info.siblings[0].size = 0
    with pytest.raises(ValueError):
        candidate_records(info)


def test_fresh_domains_and_exact_pair_budget():
    groups, digests = load_evaluation()
    assert len(groups["regression"]) == 8 and len(groups["fresh"]) == 16
    assert len(digests["fresh_sha256"]) == 64

    class Reader:
        threshold = 0.0

        def prepare(self, pairs):
            return pairs, 15

        def score(self, items, deadline):
            return [Span(-1, sentence) for _, sentence in items]

    report = evaluate_reader(Reader(), groups)
    assert report["encoded_pairs"] == 72
    assert report["splits"]["fresh"]["negative_correct"] == 8
    assert report["splits"]["fresh"]["answerable_correct"] == 0
    assert not screen(report, report)


def test_screen_requires_improvement_and_no_wrong_acceptance():
    baseline = {"encoded_pairs": 72, "splits": {
        "fresh": {"answerable_correct": 5, "negative_correct": 7, "wrong_accepted": 1},
        "regression": {"answerable_correct": 4, "negative_correct": 3, "wrong_accepted": 1}}}
    candidate = deepcopy(baseline)
    candidate["splits"]["fresh"].update(answerable_correct=6, negative_correct=8, wrong_accepted=0)
    candidate["splits"]["regression"].update(negative_correct=4, wrong_accepted=0)
    assert screen(baseline, candidate)
    assert not screen(candidate, candidate)
    candidate["splits"]["regression"]["wrong_accepted"] = 1
    assert not screen(baseline, candidate)
