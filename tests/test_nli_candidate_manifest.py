from unittest.mock import patch

import pytest

from scripts.benchmark_nli_candidate import verify_candidate_path
from src.core.nli_model_manifest import candidate_manifest


@pytest.mark.parametrize("revision, architecture, count", [
    ("704310ca0bb8eb15bca150fc1e11083cd423dd02", "deberta-v2", 7),
    ("6ebbd640507e968c1e03eec6f56edd2a79388f36", "xlm-roberta", 6),
    ("08e97d4626c80790e50f75da74ed1fecfda644af", "deberta-v2", 7),
])
def test_candidate_loader_requires_pinned_manifest(tmp_path, revision, architecture, count):
    path = tmp_path / revision
    path.mkdir()
    manifest = candidate_manifest(revision)
    assert len(manifest) == count
    assert "model.safetensors" in manifest
    assert all(len(row["sha256"]) == 64 and row["size"] > 0 for row in manifest.values())
    with patch("scripts.benchmark_nli_candidate.verify_locked_snapshot") as verify:
        assert verify_candidate_path(path, architecture) == path
        verify.assert_called_once_with(path, revision, manifest)
    manifest.clear()
    assert len(candidate_manifest(revision)) == count


def test_unknown_revision_fails_before_verification(tmp_path):
    with patch("scripts.benchmark_nli_candidate.verify_locked_snapshot") as verify:
        with pytest.raises(ValueError, match="Unapproved"):
            verify_candidate_path(tmp_path, "deberta-v2")
        verify.assert_not_called()
    with pytest.raises(ValueError, match="Unsupported"):
        candidate_manifest("unknown")


def test_wrong_architecture_fails_closed(tmp_path):
    path = tmp_path / "08e97d4626c80790e50f75da74ed1fecfda644af"
    path.mkdir()
    with patch("scripts.benchmark_nli_candidate.verify_locked_snapshot") as verify:
        with pytest.raises(ValueError, match="Unapproved"):
            verify_candidate_path(path, "xlm-roberta")
        verify.assert_not_called()


def test_manifest_verification_error_propagates(tmp_path):
    path = tmp_path / "08e97d4626c80790e50f75da74ed1fecfda644af"
    path.mkdir()
    with patch("scripts.benchmark_nli_candidate.verify_locked_snapshot",
               side_effect=ValueError("digest mismatch")):
        with pytest.raises(ValueError, match="digest mismatch"):
            verify_candidate_path(path, "deberta-v2")
