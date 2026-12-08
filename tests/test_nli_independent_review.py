import json

import pytest

from scripts.nli_independent_review import main, previous_cases
from src.core.nli_evidence_pilot import LABELS
from src.core.nli_independent_review import prepare_review, review_status, compare_reviewed


def inputs():
    sources = [{"domain": f"private-domain-{i}", "source_id": f"source-{i}",
                "edition": "v1", "rights_basis": "synthetic test",
                "text": f"Thử nghiệm {i} ghi nhận mẫu ở nhiệt độ 20 độ C."} for i in range(12)]
    proposals = [{"id": f"p{i}-{j}", "domain": source["domain"], "start": 0,
                  "end": len(source["text"]), "hypothesis": f"Giả thuyết {i}-{j}"}
                 for i, source in enumerate(sources) for j in range(3)]
    return sources, proposals


def reviews(sources, proposals):
    bundle = prepare_review(sources, proposals)
    labels = {row["id"]: LABELS[i % 3] for i, row in enumerate(bundle["cases"])}
    return [{"reviewer_id": name, "bundle_digest": bundle["digest"], "labels": dict(labels)}
            for name in ("reader-a", "reader-b")]


def test_source_offsets_and_readiness():
    args = inputs()
    bundle = prepare_review(*args)
    assert len(bundle["cases"]) == 36
    assert bundle["cases"][0]["premise"] == args[0][0]["text"]
    assert all("label" not in row for row in bundle["cases"])
    status = review_status(*args, reviews(*args))
    assert status["ready"] and status["resolved"] == 36
    assert not status["reviewer_independence_verified"]


@pytest.mark.parametrize("damage", ["offset", "duplicate", "previous", "label"])
def test_invalid_or_reused_proposal(damage):
    sources, proposals = inputs()
    prior = []
    if damage == "offset":
        proposals[0]["end"] += 1
    elif damage == "duplicate":
        proposals[1]["hypothesis"] = proposals[0]["hypothesis"]
    elif damage == "previous":
        prior = [{"id": "old", "domain": "old", "premise": "old",
                  "hypothesis": proposals[0]["hypothesis"].upper()}]
    else:
        proposals[0]["label"] = "entailment"
    with pytest.raises(ValueError):
        prepare_review(sources, proposals, prior)


@pytest.mark.parametrize("damage", ["stale", "same", "missing"])
def test_bad_review(damage):
    args = inputs()
    declarations = reviews(*args)
    if damage == "stale":
        args[0][0]["edition"] = "v2"
    elif damage == "same":
        declarations[1]["reviewer_id"] = "ＲＥＡＤＥＲ－Ａ"
    else:
        declarations[0]["labels"].pop("p0-0")
    with pytest.raises(ValueError):
        review_status(*args, declarations)


@pytest.mark.parametrize("label", ["neutral", "uncertain"])
def test_disagreement_blocks_before_scoring(label):
    args = inputs()
    declarations = reviews(*args)
    declarations[1]["labels"]["p0-0"] = label
    assert not review_status(*args, declarations)["ready"]
    def forbidden(_):
        pytest.fail("Model called before complete review")
    with pytest.raises(ValueError, match="not ready"):
        compare_reviewed(*args, declarations, {"baseline": forbidden, "candidate": forbidden})


def test_comparison_fixed_gate():
    args = inputs()
    declarations = reviews(*args)
    def perfect(pairs):
        assert len(pairs) == 36 and all(len(pair) == 2 for pair in pairs)
        return [[3 if j == i % 3 else 0 for j in range(3)] for i in range(36)]
    def false_accept(pairs):
        rows = perfect(pairs)
        rows[1] = [3, 0, 0]
        return rows
    result = compare_reviewed(*args, declarations, {"baseline": perfect, "candidate": false_accept})
    assert result["metrics"]["candidate"]["false_entailment"] == 1
    assert not result["candidate_screen_passed"] and not result["production_approved"]


def test_cli_private_output(tmp_path, capsys):
    sources, proposals = inputs()
    path, out = tmp_path / "input.json", tmp_path / "bundle.json"
    path.write_text(json.dumps({"sources": sources, "proposals": proposals}), encoding="utf-8")
    argv = ["prepare", "--input", str(path), "--out", str(out)]
    main(argv)
    assert json.loads(out.read_text()) == prepare_review(sources, proposals, previous_cases())
    assert "Thử nghiệm" not in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        main(argv)
