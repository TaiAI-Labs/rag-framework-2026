"""Authored fidelity regression examples, not independent semantic labels."""
from dataclasses import asdict
import json

import pytest

from scripts.book_semantic_verification import main
from src.books.abstractive import generate_candidates
from src.books.semantic_verification import audit_semantic_verification, fidelity_flags
from src.core.book_intelligence import BookChapter

WORK = {"work_id": "synthetic", "title": "Tài liệu", "edition": "v1",
        "source_url": "local:fixture", "rights_basis": "authored fixture"}


@pytest.mark.parametrize("claim,evidence,expected", [
    ("Dùng 5 kg.", ["Dùng 5 lít."], "numeric_unit_pair_not_in_evidence"),
    ("Dùng 5 kg và 2 lít.", ["Dùng 2 kg và 5 lít."], "numeric_unit_pair_not_in_evidence"),
    ("Có 5 kg và 2 lít.", ["Có 5 kg.", "Có 2 lít."],
     "numeric_support_distributed_across_citations"),
    ("Không mở cửa và không vào kho.", ["Không mở cửa và vào kho."],
     "negation_count_differs_from_each_citation"),
    ("Cần đóng cửa.", ["Có thể đóng cửa."], "qualification_marker_mismatch"),
    ("Có 20 phần trăm.", ["Có tối đa 20 phần trăm."], "qualification_marker_mismatch"),
    ("Visitors must leave.", ["Visitors may leave."], "qualification_marker_mismatch"),
])
def test_extended_fidelity_flags(claim, evidence, expected):
    assert expected in fidelity_flags(claim, evidence)


@pytest.mark.parametrize("claim,evidence", [
    ("Dùng 5 kg.", ["Dùng 5 kg.", "Dùng 2 lít."]),
    ("Phải đóng cửa.", ["Phải đóng cửa."]),
    ("Có 5 kg hàng.", ["Kho có 5 kg hàng."]),
])
def test_literal_and_matching_markers(claim, evidence):
    assert fidelity_flags(claim, evidence) == ()


def fixture():
    chapters = [BookChapter("a", "Tài liệu", "Dùng 5 lít. Có thể đóng cửa. Không mở kho.")]
    def generator(request, cap):
        return json.dumps({"claims": [{"text": "Dùng 5 kg.", "evidence": [1]},
                                     {"text": "Phải đóng cửa.", "evidence": [2]},
                                     {"text": "Mở kho.", "evidence": [3]}]}, ensure_ascii=False)
    report = generate_candidates(chapters, generator, len, generator_id="fixture")
    return chapters, report


def test_audit_retains_legacy_flags_and_binds_source():
    chapters, report = fixture()
    result = audit_semantic_verification(chapters, report, WORK)
    assert result["claim_count"] == 3
    assert result["baseline_flagged"] == 1
    assert result["extended_flagged"] == 3
    assert result["newly_flagged"] == 2
    assert result["claims"][2]["baseline_flags"] == ["negation_marker_mismatch"]
    assert "Dùng 5" not in json.dumps(result, ensure_ascii=False)
    assert not result["semantic_verified"] and not result["production_approved"]
    assert result == audit_semantic_verification(chapters, report, WORK)
    assert result["audit_digest"] != audit_semantic_verification(
        chapters, report, dict(WORK, edition="v2"))["audit_digest"]


def test_invalid_source_and_accounting_rejected():
    chapters, report = fixture()
    with pytest.raises(ValueError):
        audit_semantic_verification([BookChapter("a", "Tài liệu", "Nguồn khác.")], report, WORK)
    with pytest.raises(ValueError):
        audit_semantic_verification(chapters, dict(report, claim_count=99), WORK)


def test_private_cli_and_exclusive_output(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    chapters, report = fixture()
    source = tmp_path / "source.json"
    out = tmp_path / "audit.json"
    payload = dict(report)
    payload["windows"] = [{**w, "claims": [asdict(c) for c in w["claims"]]}
                          for w in report["windows"]]
    source.write_text(json.dumps({"work": WORK, "chapters": [asdict(c) for c in chapters],
                                  "report": payload}), encoding="utf-8")
    args = ["--input", str(source), "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["newly_flagged"] == 2
    with pytest.raises(FileExistsError):
        main(args)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="disabled"):
        main(args)
