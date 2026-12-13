import hashlib
from pathlib import Path

import pytest

from src.core.book_model_assets import staged_book_model


REV = "a" * 40
ASSETS = {"config.json": b"{}", "tokenizer_config.json": b"{}", "model.safetensors": b"fixture"}
LOCK = {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in ASSETS.items()}


def download(model, *, revision, local_dir, allow_patterns, token):
    assert model == "fixture/model" and revision == REV and token is False
    assert allow_patterns == sorted(LOCK)
    root = Path(local_dir)
    for name, data in ASSETS.items():
        (root / name).write_bytes(data)
    (root / ".cache").mkdir()
    return str(root)


def test_staged_snapshot_exact_inventory_and_cleanup():
    with staged_book_model(download, "fixture/model", REV, LOCK) as root:
        assert root.name == REV
        assert {p.name for p in root.iterdir()} == set(LOCK)
        assert all(not p.is_symlink() for p in root.iterdir())
    assert not root.exists()


def test_staged_snapshot_rejects_same_size_tamper():
    def bad(*args, **kwargs):
        root = Path(download(*args, **kwargs))
        (root / "model.safetensors").write_bytes(b"changed")
        return root
    with pytest.raises(ValueError, match="digest mismatch"):
        with staged_book_model(bad, "fixture/model", REV, LOCK):
            pytest.fail("Unverified weights accepted")


def test_staged_snapshot_rejects_symlink(tmp_path):
    outside = tmp_path / "outside"
    outside.write_bytes(ASSETS["model.safetensors"])

    def bad(*args, **kwargs):
        root = Path(download(*args, **kwargs))
        asset = root / "model.safetensors"
        asset.unlink()
        try:
            asset.symlink_to(outside)
        except OSError as err:
            if getattr(err, "winerror", None) == 1314:
                pytest.skip("Windows account cannot create the fixture symlink")
            raise
        return root
    with pytest.raises(ValueError, match="regular"):
        with staged_book_model(bad, "fixture/model", REV, LOCK):
            pytest.fail("Linked asset accepted")


def test_staged_snapshot_rejects_reported_symlink_without_privileges(monkeypatch):
    original = Path.is_symlink

    def flagged(path):
        return path.name == "model.safetensors" or original(path)

    monkeypatch.setattr(Path, "is_symlink", flagged)
    with pytest.raises(ValueError, match="regular"):
        with staged_book_model(download, "fixture/model", REV, LOCK):
            pytest.fail("Reported symlink accepted")


def test_staged_snapshot_rejects_linked_file_even_without_symlink_privilege(tmp_path):
    outside = tmp_path / "outside"
    outside.write_bytes(ASSETS["model.safetensors"])

    def linked(*args, **kwargs):
        root = Path(download(*args, **kwargs))
        asset = root / "model.safetensors"
        asset.unlink()
        asset.hardlink_to(outside)
        return root

    with pytest.raises(ValueError, match="regular"):
        with staged_book_model(linked, "fixture/model", REV, LOCK):
            pytest.fail("Multiply-linked asset accepted")
    assert outside.read_bytes() == ASSETS["model.safetensors"]
