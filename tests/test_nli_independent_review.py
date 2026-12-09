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


def test_private_locked_score_roles_and_unlabeled_pairs(tmp_path, monkeypatch):
    import os
    import sys
    from types import SimpleNamespace
    from scripts.nli_independent_review import (
        BASELINE_REVISION, CANDIDATE_REVISION, score_private,
    )
    from scripts import benchmark_nli_candidate as loader
    sources, proposals = inputs()
    declarations = reviews(sources, proposals)
    baseline, candidate = tmp_path / BASELINE_REVISION, tmp_path / CANDIDATE_REVISION
    baseline.mkdir()
    candidate.mkdir()
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY",
                "RAG_DISABLE_DOTENV", "TOKENIZERS_PARALLELISM"):
        monkeypatch.setenv(key, "0")
    events = []
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(
        set_num_threads=lambda _: None, set_num_interop_threads=lambda _: None))

    def verify(path, architecture):
        assert architecture == "deberta-v2"
        assert os.environ["HF_HUB_OFFLINE"] == "1"
        events.append(("verify", path.name))
        return path

    def infer(path, pairs, architecture):
        assert len(events) >= 2 and events[:2] == [
            ("verify", BASELINE_REVISION), ("verify", CANDIDATE_REVISION)]
        assert len(pairs) == 36 and all(len(pair) == 2 for pair in pairs)
        assert all(pair[1].startswith("Giả thuyết") for pair in pairs)
        events.append(("infer", path.name))
        return [[3 if j == i % 3 else 0 for j in range(3)] for i in range(36)], {}

    monkeypatch.setattr(loader, "verify_candidate_path", verify)
    monkeypatch.setattr(loader, "score_pairs", infer)
    result = score_private({"sources": sources, "proposals": proposals},
                           declarations, [], baseline, candidate)
    assert result["candidate_screen_passed"] and result["model_identity_verified"]
    assert result["model_revisions"] == {"baseline": BASELINE_REVISION,
                                         "candidate": CANDIDATE_REVISION}
    assert not result["production_approved"] and not result["reviewer_independence_verified"]
    assert "cases" not in result
    assert events[-2:] == [("infer", BASELINE_REVISION), ("infer", CANDIDATE_REVISION)]


def test_private_score_rejects_ci(monkeypatch, tmp_path):
    from scripts.nli_independent_review import score_private
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(RuntimeError, match="not allowed"):
        score_private({}, [], [], tmp_path, tmp_path)


def test_private_score_rejects_unresolved_before_path_access(monkeypatch, tmp_path):
    from scripts.nli_independent_review import score_private
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    sources, proposals = inputs()
    declarations = reviews(sources, proposals)
    declarations[1]["labels"]["p0-0"] = "uncertain"
    with pytest.raises(ValueError, match="not ready"):
        score_private({"sources": sources, "proposals": proposals}, declarations, [],
                      tmp_path / "missing", tmp_path / "missing")


def test_private_score_rejects_swapped_models(monkeypatch, tmp_path):
    from scripts.nli_independent_review import (
        BASELINE_REVISION, CANDIDATE_REVISION, score_private,
    )
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    sources, proposals = inputs()
    baseline, candidate = tmp_path / BASELINE_REVISION, tmp_path / CANDIDATE_REVISION
    baseline.mkdir()
    candidate.mkdir()
    with pytest.raises(ValueError, match="revision for role"):
        score_private({"sources": sources, "proposals": proposals},
                      reviews(sources, proposals), [], candidate, baseline)


def test_locked_pair_scorer_rejects_labels_or_partial_before_loading(tmp_path):
    from scripts.benchmark_nli_candidate import score_pairs
    for pairs in ([("premise", "hypothesis")] * 35,
                  [("premise", "hypothesis", "entailment")] * 36):
        with pytest.raises(ValueError, match="36 unlabeled"):
            score_pairs(tmp_path / "missing", pairs, "deberta-v2")


def test_nli_preflight_rejects_late_oversized_pair(monkeypatch):
    from types import SimpleNamespace
    from scripts import benchmark_nli_candidate as loader
    monkeypatch.setattr(loader, "monotonic", lambda: 0)
    seen = []

    def tokenizer(premise, hypothesis, **kwargs):
        assert kwargs == {"return_tensors": "pt", "truncation": False}
        seen.append((premise, hypothesis))
        return {"input_ids": SimpleNamespace(shape=(1, 513 if len(seen) == 36 else 512))}

    with pytest.raises(ValueError, match="token bound"):
        loader._prepare_pairs(tokenizer, [("p", "h")] * 36, 180)
    assert len(seen) == 36


def test_nli_preflight_preserves_order_and_exact_token_boundary(monkeypatch):
    from types import SimpleNamespace
    from scripts import benchmark_nli_candidate as loader
    monkeypatch.setattr(loader, "monotonic", lambda: 0)

    def tokenizer(premise, hypothesis, **kwargs):
        assert kwargs["truncation"] is False
        return {"input_ids": SimpleNamespace(shape=(1, 512), premise=premise, hypothesis=hypothesis)}

    pairs = [(str(i), str(i+1)) for i in range(36)]
    prepared = loader._prepare_pairs(tokenizer, pairs, 180)
    assert [(row["input_ids"].premise, row["input_ids"].hypothesis)
            for row, _ in prepared] == pairs


def test_nli_preflight_deadline_before_encoding(monkeypatch):
    from scripts import benchmark_nli_candidate as loader
    monkeypatch.setattr(loader, "monotonic", lambda: 180)
    def forbidden(*args, **kwargs):
        pytest.fail("Tokenizer invoked after deadline")
    with pytest.raises(TimeoutError, match="preflight"):
        loader._prepare_pairs(forbidden, [("p", "h")] * 36, 180)


@pytest.mark.parametrize("clock_values,expected_calls", [([180], 0), ([0, 180], 1)])
def test_nli_forward_deadline_rejects_partial_results(monkeypatch, clock_values, expected_calls):
    from scripts import benchmark_nli_candidate as loader
    ticks = iter(clock_values)
    monkeypatch.setattr(loader, "monotonic", lambda: next(ticks))
    calls = []
    def model(**kwargs):
        calls.append(kwargs)
        return None
    with pytest.raises(TimeoutError, match="deadline"):
        loader._score_prepared(model, [({"input_ids": 1}, 0)], 180)
    assert len(calls) == expected_calls
