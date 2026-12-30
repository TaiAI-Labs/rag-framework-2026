"""Opt-in deterministic claim fidelity audit, not semantic entailment.

Retain every V1 risk flag. New flags are review prompts, not contradiction
verdicts. No inference, automatic repair, quarantine restoration or release.
"""
from collections import Counter
import re

from src.books.claim_review_protocol import _digest, prepare_claim_review
from src.books.evidence_review import NEGATION, _normalize, _numbers, review_candidates

# Only explicit number/unit combinations. Never convert units or assume
# equivalence between numeric spellings, currencies or time periods.
_UNIT = re.compile(
    r"(?<!\w)([+\-−]?\d+(?:[.,:/]\d+)*)\s*"
    r"(%|phần trăm|triệu đồng|tỷ đồng|nghìn đồng|usd|vnd|đồng|"
    r"kilôgam|kg|gram|g|mg|ml|lít|km|cm|mm|m|giây|phút|giờ|ngày|"
    r"tuần|tháng|năm|seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
    r"percent|liters?|kilograms?)(?!\w)"
)
# Explicit markers only. Multiword matches take precedence over their suffixes.
_MARKER = re.compile(
    r"\b(?:không nhất thiết|không được|chưa chắc|có thể|có khả năng|"
    r"nhiều khả năng|ước tính|xấp xỉ|ít nhất|tối thiểu|tối đa|"
    r"không quá|không dưới|chỉ khi|nếu|trừ khi|cần|nên|phải|"
    r"must not|may not|at least|at most|no more than|no less than|"
    r"only if|unless|approximately|estimated|possibly|probably|"
    r"must|should|may|might|could|if)\b"
)


def _units(text):
    return Counter(m.groups() for m in _UNIT.finditer(text))


def _markers(text):
    return Counter(m.group() for m in _MARKER.finditer(text))


def _contained(needed, available):
    return not (needed - available)


def fidelity_flags(claim_text, cited_texts):
    """Conservative lexical diagnostics for one already validated claim.

    Single-sentence coverage is a warning for multi-source reasoning, not a
    prohibition. Exact source matches bypass new warnings only; legacy flags
    still apply. Markers are literal, not a scope or modality parser.
    """
    claim = _normalize(claim_text)
    evidence = tuple(_normalize(e) for e in cited_texts)
    if not evidence:
        raise ValueError("Evidence required")
    if claim in evidence:
        return ()
    flags = []
    units = _units(claim)
    numbers = _numbers(claim)
    markers = _markers(claim)
    pooled_units = sum((_units(e) for e in evidence), Counter())
    pooled_numbers = sum((_numbers(e) for e in evidence), Counter())
    if units - pooled_units:
        flags.append("numeric_unit_pair_not_in_evidence")
    if (len(evidence) > 1 and numbers and _contained(numbers, pooled_numbers)
            and not any(_contained(numbers, _numbers(e)) for e in evidence)):
        flags.append("numeric_support_distributed_across_citations")
    negations = len(NEGATION.findall(claim))
    if all(negations != len(NEGATION.findall(e)) for e in evidence):
        flags.append("negation_count_differs_from_each_citation")
    # Compare entire literal marker multiset, not just existence. A legitimate
    # paraphrase or multi-source claim can be flagged and needs human review.
    if all(markers != _markers(e) for e in evidence):
        flags.append("qualification_marker_mismatch")
    return tuple(flags)


def audit_semantic_verification(chapters, report, work):
    """Rebuild source-bound claim bundle and compare V1 vs V3 risk coverage.

    Output only identifiers, offsets, risk flags and counts; never source or
    generated prose. A zero-flag claim is still unverified.
    """
    bundle = prepare_claim_review(chapters, report, work)
    baseline = review_candidates(chapters, report)
    base_rows = iter(baseline["claims"])
    result = []
    counts = Counter()
    for chapter in bundle["chapters"]:
        for row in chapter["claims"]:
            prior = next(base_rows, None)
            if (prior is None or prior["chapter_key"] != chapter["key"]
                    or prior["claim"].text != row["text"]
                    or [{"start": e.start, "end": e.end, "text": e.text}
                        for e in prior["claim"].evidence] != row["evidence"]):
                raise ValueError("Claim verification accounting mismatch")
            old = tuple(prior["flags"])
            extra = fidelity_flags(row["text"], [e["text"] for e in row["evidence"]])
            flags = old + extra
            counts.update(flags)
            result.append({"id": row["id"], "chapter_key": chapter["key"],
                           "source_sha256": chapter["source_sha256"],
                           "citation_offsets": [[e["start"], e["end"]] for e in row["evidence"]],
                           "baseline_flags": list(old), "additional_flags": list(extra),
                           "requires_review": bool(flags), "semantic_verified": False})
    if next(base_rows, None) is not None or len(result) != baseline["claim_count"]:
        raise RuntimeError("Incomplete claim verification")
    payload = {"schema": "book-semantic-verification-v3-diagnostic",
               "bundle_digest": bundle["digest"], "claim_count": len(result),
               "baseline_flagged": baseline["flagged_claims"],
               "extended_flagged": sum(r["requires_review"] for r in result),
               "newly_flagged": sum(not r["baseline_flags"] and bool(r["additional_flags"])
                                    for r in result),
               "flag_counts": dict(sorted(counts.items())), "claims": result,
               "semantic_verified": False, "production_approved": False,
               "scope": "deterministic_review_triage_only"}
    return {**payload, "audit_digest": _digest(payload)}
