"""Synthetic-only contract prototype; no CLI, model loading or file/network IO.

This is not a public-corpus adapter or proof of approval. The caller supplies
in-memory synthetic fixtures and a separately trusted manifest digest.
Never pass real sources or reviewer submissions to this prototype.
"""
import hashlib
import hmac
import json
import re

SCOPE = "synthetic_hosted_contract_v1"
BLOBS = frozenset(("source.json", "review-a.json", "review-b.json", "plan.json"))
FIELDS = frozenset(("scope", "candidate_commit", "model_revision", "blobs"))
MAX_MANIFEST = 16_384
MAX_BLOB = 65_536


def _fail():
    # Fixed error deliberately omits arbitrary input content and paths.
    raise ValueError("Synthetic package contract rejected")


def _hex(value, size):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % size, value) is not None


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail()
        result[key] = value
    return result


def _reject_constant(_):
    _fail()


def verify_synthetic_package(manifest_bytes, blobs, *, trusted_manifest_digest,
                             candidate_commit, model_revision):
    """Return allowlisted metadata only; reject before any downstream work."""
    if (type(manifest_bytes) is not bytes or not 0 < len(manifest_bytes) <= MAX_MANIFEST
            or not _hex(trusted_manifest_digest, 64)
            or not _hex(candidate_commit, 40) or not _hex(model_revision, 40)
            or not hmac.compare_digest(_sha(manifest_bytes), trusted_manifest_digest)):
        _fail()
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"), object_pairs_hook=_unique,
                              parse_constant=_reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        _fail()
    if (type(manifest) is not dict or set(manifest) != FIELDS or manifest["scope"] != SCOPE
            or manifest["candidate_commit"] != candidate_commit
            or manifest["model_revision"] != model_revision):
        _fail()
    declared = manifest["blobs"]
    if (type(declared) is not dict or set(declared) != BLOBS
            or type(blobs) is not dict or set(blobs) != BLOBS):
        _fail()
    for name in BLOBS:
        expected, data = declared[name], blobs[name]
        if (not _hex(expected, 64) or type(data) is not bytes
                or not 0 < len(data) <= MAX_BLOB
                or not hmac.compare_digest(_sha(data), expected)):
            _fail()
    if declared["review-a.json"] == declared["review-b.json"]:
        # Synthetic slot collision only; real independence is external.
        _fail()
    return {"scope": SCOPE, "manifest_sha256": trusted_manifest_digest,
            "blob_count": len(BLOBS), "total_bytes": sum(map(len, blobs.values())),
            "integrity_verified": True, "independent_holdout_verified": False,
            "production_approved": False}


def synthetic_gate_status(hierarchy_passed, compression_passed, partition_passed):
    """Expose distinct authored verdicts without granting acceptance."""
    if any(type(flag) is not bool for flag in
           (hierarchy_passed, compression_passed, partition_passed)):
        _fail()
    blockers = []
    if not hierarchy_passed:
        blockers.append("authored_hierarchy")
    if not compression_passed:
        blockers.append("authored_compression")
    blockers.append("independent_evidence_not_verified")
    return {"scope": SCOPE, "hierarchy_passed": hierarchy_passed,
            "compression_passed": compression_passed, "partition_diagnostic_passed": partition_passed,
            "blockers": blockers, "decision": "HOLD", "production_approved": False}
