import hashlib
import json

import pytest

from scripts.m05_hosted_synthetic_contract import (
    MAX_BLOB, MAX_MANIFEST, SCOPE, synthetic_gate_status, verify_synthetic_package,
)

COMMIT = "a" * 40
MODEL = "b" * 40


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package():
    blobs = {"source.json": b"SYNTHETIC_SOURCE_CANARY",
             "review-a.json": b"synthetic-slot-a", "review-b.json": b"synthetic-slot-b",
             "plan.json": b"synthetic-plan"}
    manifest = {"scope": SCOPE, "candidate_commit": COMMIT, "model_revision": MODEL,
                "blobs": {name: sha(value) for name, value in blobs.items()}}
    return manifest, blobs


def encode(manifest):
    return json.dumps(manifest, sort_keys=True).encode()


def verify(raw, blobs, digest=None, commit=COMMIT, model=MODEL):
    return verify_synthetic_package(raw, blobs, trusted_manifest_digest=sha(raw) if digest is None else digest,
                                    candidate_commit=commit, model_revision=model)


def test_valid_package_emits_metadata_only():
    manifest, blobs = package()
    report = verify(encode(manifest), blobs)
    assert report["integrity_verified"] is True
    assert report["blob_count"] == 4
    assert report["total_bytes"] == sum(map(len, blobs.values()))
    assert report["independent_holdout_verified"] is False
    assert report["production_approved"] is False
    assert "SYNTHETIC_SOURCE_CANARY" not in json.dumps(report)
    assert "synthetic-slot" not in json.dumps(report)


@pytest.mark.parametrize("field,value", [
    ("scope", "private"), ("scope", "public"), ("candidate_commit", "c" * 40),
    ("model_revision", "d" * 40), ("owner_approved", True), ("scope", True),
])
def test_manifest_scope_and_binding_fail_closed(field, value):
    manifest, blobs = package()
    manifest[field] = value
    with pytest.raises(ValueError, match="^Synthetic package contract rejected$"):
        verify(encode(manifest), blobs)


@pytest.mark.parametrize("digest", ["0" * 64, "not-a-digest", True])
def test_independent_manifest_digest_required(digest):
    manifest, blobs = package()
    with pytest.raises(ValueError):
        verify(encode(manifest), blobs, digest=digest)


@pytest.mark.parametrize("raw", [
    b'{"scope":"x","scope":"y"}', b'{"blobs":{"a":1,"a":2}}',
    b'{"x":NaN}', b'\xff', b'[]', b'{' + b'[' * 1500, b'x' * (MAX_MANIFEST + 1),
])
def test_malformed_and_oversize_manifest(raw):
    _, blobs = package()
    with pytest.raises(ValueError, match="^Synthetic package contract rejected$"):
        verify(raw, blobs)


@pytest.mark.parametrize("variant", ["missing", "extra", "traversal", "changed", "empty", "oversize", "not_bytes"])
def test_blob_allowlist_digest_and_bounds(variant):
    manifest, blobs = package()
    if variant == "missing":
        del blobs["plan.json"]
    elif variant == "extra":
        blobs["extra.json"] = b"extra"
    elif variant == "traversal":
        blobs["../source.json"] = blobs.pop("source.json")
        manifest["blobs"]["../source.json"] = manifest["blobs"].pop("source.json")
    elif variant == "changed":
        blobs["source.json"] += b"mutation"
    elif variant == "not_bytes":
        blobs["source.json"] = "not bytes"
    else:
        blobs["source.json"] = b"" if variant == "empty" else b"x" * (MAX_BLOB + 1)
        manifest["blobs"]["source.json"] = sha(blobs["source.json"])
    with pytest.raises(ValueError, match="^Synthetic package contract rejected$") as exc:
        verify(encode(manifest), blobs)
    assert "SYNTHETIC_SOURCE_CANARY" not in str(exc.value)


def test_duplicate_synthetic_review_slots_rejected():
    manifest, blobs = package()
    blobs["review-b.json"] = blobs["review-a.json"]
    manifest["blobs"]["review-b.json"] = sha(blobs["review-b.json"])
    with pytest.raises(ValueError):
        verify(encode(manifest), blobs)


@pytest.mark.parametrize("flags,expected", [
    ((True, False, True), ["authored_compression", "independent_evidence_not_verified"]),
    ((False, True, True), ["authored_hierarchy", "independent_evidence_not_verified"]),
    ((True, True, True), ["independent_evidence_not_verified"]),
    ((False, False, False), ["authored_hierarchy", "authored_compression", "independent_evidence_not_verified"]),
])
def test_distinct_gate_status_never_promotes(flags, expected):
    report = synthetic_gate_status(*flags)
    assert report["decision"] == "HOLD"
    assert report["blockers"] == expected
    assert report["production_approved"] is False


@pytest.mark.parametrize("flag", [1, "true", None])
def test_truthy_gate_values_rejected(flag):
    with pytest.raises(ValueError):
        synthetic_gate_status(True, flag, True)
