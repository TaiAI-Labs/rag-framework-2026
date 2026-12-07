"""No model downloads: verify strict offline loader contract."""
import sys
from types import SimpleNamespace

import pytest

from scripts.benchmark_nli_candidate import _CANDIDATE_MANIFEST, _load_local_model
from scripts.benchmark_nli_candidate_v3 import _CANDIDATE_MANIFEST as V3_MANIFEST


@pytest.mark.parametrize("architecture,revision", [
    ("deberta-v2", "704310ca0bb8eb15bca150fc1e11083cd423dd02"),
    ("deberta-v2", "08e97d4626c80790e50f75da74ed1fecfda644af"),
    ("xlm-roberta", "6ebbd640507e968c1e03eec6f56edd2a79388f36"),
])
def test_locked_local_loader(monkeypatch, tmp_path, architecture, revision):
    calls = []
    tokenizer = object()
    model = SimpleNamespace(eval=lambda: "evaluated")

    def load_tokenizer(path, **kwargs):
        calls.append((path, kwargs))
        return tokenizer

    def load_model(path, **kwargs):
        calls.append((path, kwargs))
        return model

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32="float32"))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=SimpleNamespace(from_pretrained=load_tokenizer),
        AutoModelForSequenceClassification=SimpleNamespace(from_pretrained=load_model)))
    path = tmp_path / revision
    assert _load_local_model(path, architecture) == (tokenizer, "evaluated")
    assert len(calls) == 2
    for local_path, opts in calls:
        assert local_path == path
        assert opts["revision"] == revision
        assert opts["local_files_only"] is True
        assert opts["trust_remote_code"] is False
    assert calls[1][1]["use_safetensors"] is True


def test_revision_mismatch_rejected(monkeypatch, tmp_path):
    def unexpected(*args, **kwargs):
        pytest.fail("unverified revision reached loader")
    mock = SimpleNamespace(from_pretrained=unexpected)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(float32="float32"))
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=mock, AutoModelForSequenceClassification=mock))
    with pytest.raises(ValueError, match="revision"):
        _load_local_model(tmp_path / "main", "xlm-roberta")


def test_candidate_manifest_is_complete():
    assert set(_CANDIDATE_MANIFEST) == {
        "config.json", "model.safetensors", "sentencepiece.bpe.model",
        "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json"}
    assert all(set(v) == {"size", "sha256"} and len(v["sha256"]) == 64 and v["size"] > 0
               for v in _CANDIDATE_MANIFEST.values())


def test_v3_manifest_is_complete():
    assert set(V3_MANIFEST) == {
        "added_tokens.json", "config.json", "model.safetensors", "special_tokens_map.json",
        "spm.model", "tokenizer.json", "tokenizer_config.json"}
    assert all(set(v) == {"size", "sha256"} and len(v["sha256"]) == 64 and v["size"] > 0
               for v in V3_MANIFEST.values())
