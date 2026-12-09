from copy import deepcopy

import pytest

from scripts.router_qa_candidate import ASSET_LOCK, FILES, WEIGHT
from scripts.router_qa_replay import replay_case, summarize, validate_choices
from src.core.answerability_evidence_adapter import Span


def fixture():
    case = {"id": "a", "tags": ["balanced"], "question": "Thời hạn bảo quản mẫu thử là bao lâu?",
            "sources": ["manual"], "evidence": ["36 giờ"]}
    text = "Mẫu thử được bảo quản trong 36 giờ."
    other = "Mẫu đối chứng được bảo quản trong 24 giờ."
    corpus = {"manual": text, "other": other}
    row = {"correct": False, "scope_ok": True, "candidates": {"scope_ok": True},
           "qa_replay": [{"id": "S1.1", "source": "manual", "text": text},
                         {"id": "S2.1", "source": "other", "text": other}],
           "semantic": {"completed": True, "semantic_scores": {"S1.1": 2, "S2.1": 1},
                        "qa_margins": {"S1.1": 1, "S2.1": 2}, "semantic_selected": ["S1.1"]}}
    return row, case, corpus


class Reader:
    threshold = 0.0

    def prepare(self, pairs):
        return pairs, 20

    def score(self, items, deadline):
        return [Span(3-i, sentence) for i, (_, sentence) in enumerate(items)]


def test_offline_consensus_recovery_and_negative_risk():
    row, case, corpus = fixture()
    outcome = replay_case(Reader(), row, case, corpus, 0)
    assert outcome["correct"] and outcome["selected"] == ["S1.1"]
    assert summarize([outcome])["recovered"] == 1
    case.update(tags=["negative"], sources=[], evidence=[])
    outcome = replay_case(Reader(), row, case, corpus, 0)
    assert summarize([outcome])["wrong_accepted"] == 1


def test_disagreement_abstains():
    row, case, corpus = fixture()
    row["semantic"]["semantic_selected"] = ["S2.1"]
    result = replay_case(Reader(), row, case, corpus, 0)
    assert not result["answered"] and not result["correct"]


@pytest.mark.parametrize("damage", ["foreign", "changed", "missing", "scope", "duplicate"])
def test_replay_rejects_invalid_candidate(damage):
    row, case, corpus = deepcopy(fixture())
    if damage == "foreign":
        row["qa_replay"][0]["source"] = "denied"
    elif damage == "changed":
        row["qa_replay"][0]["text"] = "Fabricated"
    elif damage == "missing":
        row["qa_replay"].pop()
    elif damage == "scope":
        row["candidates"]["scope_ok"] = False
    else:
        row["qa_replay"].append(row["qa_replay"][0])
    with pytest.raises(ValueError):
        validate_choices(row, case, corpus)


def test_verified_asset_lock_complete():
    assert set(ASSET_LOCK) == set(FILES)
    assert ASSET_LOCK["model.safetensors"]["sha256"] == WEIGHT
    assert all(r["size"] > 0 and len(r["sha256"]) == 64 for r in ASSET_LOCK.values())
