"""Private, source-bound argument role review; not autonomous criticism.

Two declared readers label the roles of every frozen candidate claim.
Only supported, risk-screened claims with agreed roles enter the outline.
A missing limitation/counterargument is not proof that the book has none.
"""
import unicodedata

from src.books.claim_review_protocol import _digest, prepare_claim_review
from src.books.multilevel_summary import build_multilevel_summary
from src.books.synthesis import PROFILES


ROLES = ("thesis", "argument", "evidence", "counterargument",
         "source_stated_limitation", "other", "uncertain")


def prepare_critical_review(chapters, report, work):
    """Freeze original claims and role vocabulary before exposing any selection."""
    bundle = prepare_claim_review(chapters, report, work)
    payload = {"schema": "book-critical-role-review-v1", "claim_bundle": bundle,
               "role_vocabulary": list(ROLES), "scope": "source_stated_role_only"}
    return {**payload, "digest": _digest(payload)}


def _role_labels(review, bundle, ids):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid critical role review")
    reviewer = review["reviewer_id"]
    if (not isinstance(reviewer, str) or not reviewer.strip()
            or reviewer != reviewer.strip() or len(reviewer) > 128
            or any(ord(c) < 32 for c in reviewer)):
        raise ValueError("Invalid role reviewer declaration")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale critical role bundle")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != ids
            or any(not isinstance(v, str) or v not in ROLES for v in labels.values())):
        raise ValueError("Incomplete or invalid critical roles")
    return unicodedata.normalize("NFKC", reviewer).casefold(), labels


def assemble_critical_review(chapters, report, work, claim_reviews, role_reviews,
                             *, profile="standard", risk_policy="fidelity_v3"):
    """Build a role-organized outline from existing reviewed claims, without rewriting.

    Role disagreements are unresolved; never infer a missing argument or
    invent a weakness. Preserve exact citations and the whole claim ledger.
    The profile budget is inherited; removing an unresolved role does not
    trigger a new selection or restore an excluded claim.
    """
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Invalid critical review profile")
    bundle = prepare_critical_review(chapters, report, work)
    original = {row["id"]: (c, row) for c in bundle["claim_bundle"]["chapters"]
                for row in c["claims"]}
    ids = set(original)
    if not isinstance(role_reviews, (list, tuple)) or len(role_reviews) != 2:
        raise ValueError("Exactly two critical role reviews required")
    ra, a = _role_labels(role_reviews[0], bundle, ids)
    rb, b = _role_labels(role_reviews[1], bundle, ids)
    if ra == rb:
        raise ValueError("Distinct role reviewer declarations required")
    agreed = {k: a[k] for k in ids if a[k] == b[k] and a[k] != "uncertain"}
    unresolved = ids - set(agreed)

    levels = build_multilevel_summary(chapters, report, work, claim_reviews,
                                      risk_policy=risk_policy)
    if levels["bundle_digest"] != bundle["claim_bundle"]["digest"]:
        raise ValueError("Critical review claim bundle mismatch")
    level = next(row for row in levels["profiles"] if row["profile"] == profile)
    selected = set(level["selected_ids"])
    excluded = {row["id"] for row in levels["excluded_claims"]}
    budget = set(level["budget_omitted_ids"])
    if (selected & excluded or selected & budget or excluded & budget
            or selected | excluded | budget != ids):
        raise ValueError("Incomplete critical review claim partition")

    sections = {role: [] for role in ROLES if role != "uncertain"}
    seen = set()
    for chapter in level["chapters"]:
        for row in chapter["claims"]:
            key = row["id"]
            original_chapter, original_row = original[key]
            if (key in seen or key not in selected or row != original_row
                    or chapter["key"] != original_chapter["key"]
                    or chapter["source_sha256"] != original_chapter["source_sha256"]):
                raise ValueError("Critical review citation or claim mismatch")
            seen.add(key)
            if key in agreed:
                sections[agreed[key]].append({"chapter_key": chapter["key"],
                                              "source_sha256": chapter["source_sha256"], **row})
    if seen != selected:
        raise ValueError("Incomplete critical review selected claims")
    included = selected & set(agreed)
    unresolved_selected = selected & unresolved
    if len(included) + len(unresolved_selected) + len(excluded) + len(budget) != len(ids):
        raise RuntimeError("Incomplete critical review accounting")

    coverage = []
    for role, rows in sections.items():
        population = {key for key, label in agreed.items() if label == role}
        covered = included & population
        if {row["id"] for row in rows} != covered:
            raise RuntimeError("Critical role section mismatch")
        coverage.append({"role": role, "agreed_claims": len(population),
                         "included_claims": len(covered),
                         "excluded_ids": sorted(population & excluded),
                         "budget_omitted_ids": sorted(population & budget),
                         "status": ("present_in_outline" if covered else
                                    "not_selected" if population else "not_observed_in_agreed_roles"),
                         "claims": rows})
    payload = {"schema": "book-critical-reviewed-outline-v1", "work_id": work["work_id"],
               "role_bundle_digest": bundle["digest"],
               "claim_bundle_digest": levels["bundle_digest"],
               "claim_review_digest": levels["review_digest"],
               "role_review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": role_reviews}),
               "multilevel_audit_digest": levels["audit_digest"], "profile": profile,
               "risk_policy": risk_policy, "word_cap": level["word_cap"],
               "source_profile_word_count": level["word_count"],
               "claim_count": len(ids), "included_claims": len(included),
               "agreed_roles": len(agreed), "role_unresolved_ids": sorted(unresolved),
               "role_unresolved_selected_ids": sorted(unresolved_selected),
               "risk_or_review_excluded_claims": levels["excluded_claims"],
               "budget_omitted_ids": sorted(budget), "sections": coverage,
               "scope": "source_bound_role_outline_not_independent_critique",
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "semantic_verified": False, "summary_complete": False,
               "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
