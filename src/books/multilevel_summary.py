"""Nested private reviewed summaries, not generated or verified prose.

Use one comprehensive reviewed draft as a bounded pool. Smaller profiles
are nested subsets of that pool. No new claims, model calls, or restoration
of excluded claims. Preserve original citations and account for omissions.
"""
from src.books.claim_review_protocol import _digest, assemble_reviewed_candidates
from src.books.synthesis import PROFILES
from src.core.book_intelligence import words


def build_multilevel_summary(chapters, report, work, reviews, *, risk_policy="baseline"):
    """Produce all existing word-cap profiles with monotonic claim inclusion."""
    draft = assemble_reviewed_candidates(chapters, report, work, reviews,
                                         profile="comprehensive", risk_policy=risk_policy)
    groups = [c["claims"] for c in draft["chapters"]]
    pool = {}
    chapter_for = {}
    for i, rows in enumerate(groups):
        for row in rows:
            key = row["id"]
            if key in pool:
                raise ValueError("Duplicate reviewed pool claim")
            count = len(words(row["text"]))
            if count < 1:
                raise ValueError("Empty reviewed pool claim")
            pool[key] = (row, count)
            chapter_for[key] = i
    excluded = [r["id"] for r in draft["excluded_claims"]]
    outside = draft["budget_omitted_ids"]
    all_ids = list(pool) + excluded + outside
    if (len(pool) != draft["selected_claims"] or len(all_ids) != draft["claim_count"]
            or len(set(all_ids)) != len(all_ids)
            or sum(n for _, n in pool.values()) != draft["word_count"]):
        raise ValueError("Incomplete reviewed pool accounting")

    # Same round-robin priority across all profiles; no claim can disappear
    # as the budget increases, even if greedy selection would choose another.
    priority = [row["id"] for rank in range(max(map(len, groups), default=0))
                for group in groups for row in group[rank:rank+1]]
    selected = set()
    used = 0
    profiles = []
    for profile, cap in sorted(PROFILES.items(), key=lambda item: item[1]):
        previous = set(selected)
        for key in priority:
            if key not in selected and used + pool[key][1] <= cap:
                selected.add(key)
                used += pool[key][1]
        if not previous <= selected or used > cap:
            raise RuntimeError("Invalid nested summary budget")
        rows = [{**{k: c[k] for k in ("key", "title", "source_sha256")},
                 "claims": [row for row in c["claims"] if row["id"] in selected]}
                for c in draft["chapters"]]
        omitted = [key for key in priority if key not in selected] + outside
        if len(selected) + len(omitted) + len(excluded) != draft["claim_count"]:
            raise RuntimeError("Incomplete nested omission accounting")
        profiles.append({"profile": profile, "word_cap": cap, "word_count": used,
                         "selected_claims": len(selected), "selected_ids": sorted(selected),
                         "added_ids": sorted(selected - previous), "budget_omitted_ids": omitted,
                         "covered_chapters": len({chapter_for[key] for key in selected}),
                         "omitted_chapters": [c["key"] for c in rows if not c["claims"]],
                         "chapters": rows, "summary_complete": False})
    if selected != set(pool):
        raise RuntimeError("Comprehensive profile did not include complete reviewed pool")
    payload = {"schema": "book-multilevel-reviewed-summary-v1", "work_id": work["work_id"],
               "bundle_digest": draft["bundle_digest"], "review_digest": draft["review_digest"],
               "risk_policy": risk_policy, "fidelity_audit_digest": draft.get("fidelity_audit_digest"),
               "claim_count": draft["claim_count"], "pool_claims": len(pool),
               "pool_word_count": draft["word_count"],
               "excluded_claims": draft["excluded_claims"],
               "comprehensive_budget_omitted_ids": outside, "profiles": profiles,
               "nested_profiles": True, "word_scope": "claim_text_only",
               "scope": "private_reviewed_candidate_assembly_not_generation",
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "semantic_verified": False, "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
