"""Private exact-citation reading map across nested reviewed summaries.

This map reports coverage and omissions, not semantic understanding.
It never restores excluded content or generates new claims.
"""
import unicodedata

from src.books.claim_review_protocol import _digest, prepare_claim_review
from src.books.multilevel_summary import build_multilevel_summary
from src.books.review_protocol import _labels, prepare_review


def build_deep_reading_map(chapters, report, work, claim_reviews, salience_reviews,
                           *, risk_policy="baseline"):
    """Rebuild source and reviewed levels; trace all source sentence IDs."""
    source = prepare_review(chapters, work)
    ids = {s["id"] for c in source["chapters"] for s in c["sentences"]}
    if not isinstance(salience_reviews, (list, tuple)) or len(salience_reviews) != 2:
        raise ValueError("Exactly two salience reviews required")
    ra, a = _labels(salience_reviews[0], source, ids)
    rb, b = _labels(salience_reviews[1], source, ids)
    if unicodedata.normalize("NFKC", ra).casefold() == unicodedata.normalize("NFKC", rb).casefold():
        raise ValueError("Distinct salience reviewer declarations required")
    important = {k for k in ids if a[k] == b[k] == "important"}
    other = {k for k in ids if a[k] == b[k] == "other"}
    unresolved = ids - important - other
    if not important or not other:
        raise ValueError("Reading map requires agreed important and other sentences")

    bundle = prepare_claim_review(chapters, report, work)
    levels = build_multilevel_summary(chapters, report, work, claim_reviews,
                                      risk_policy=risk_policy)
    if levels["bundle_digest"] != bundle["digest"]:
        raise ValueError("Reading map claim bundle mismatch")
    lookup = {(c["key"], c["sha256"], s["start"], s["end"], s["text"]): s["id"]
              for c in source["chapters"] for s in c["sentences"]}
    # Track exact original evidence spans, never semantic equivalence.
    claims = {}
    for c in bundle["chapters"]:
        for row in c["claims"]:
            refs = set()
            for e in row["evidence"]:
                key = (c["key"], c["source_sha256"], e["start"], e["end"], e["text"])
                if key not in lookup:
                    raise ValueError("Reading map citation mismatch")
                refs.add(lookup[key])
            if row["id"] in claims or not refs:
                raise ValueError("Invalid reading map claim")
            claims[row["id"]] = refs
    excluded = {r["id"] for r in levels["excluded_claims"]}
    outside = set(levels["comprehensive_budget_omitted_ids"])
    pool = set(levels["profiles"][-1]["selected_ids"])
    if (excluded & outside or excluded & pool or outside & pool
            or excluded | outside | pool != set(claims)):
        raise ValueError("Incomplete reading map claim partition")

    def cited(keys):
        return {sid for key in keys for sid in claims[key]}

    all_cited = cited(claims)
    pool_cited = cited(pool)
    outside_cited = cited(outside)
    excluded_cited = cited(excluded)
    results = []
    previous = set()
    first_level = {}
    for profile in levels["profiles"]:
        selected = set(profile["selected_ids"])
        if not selected <= pool:
            raise ValueError("Reading map selection outside pool")
        covered = cited(selected)
        if not previous <= covered:
            raise ValueError("Nonmonotonic reading map coverage")
        for sid in covered - previous:
            first_level[sid] = profile["profile"]
        # Mutually exclusive omission reasons, prioritized by available
        # candidate path rather than by the existence of any risky citation.
        misses = {
            "never_cited": important - all_cited,
            "only_excluded_claims": (important & excluded_cited) - pool_cited - outside_cited,
            "outside_comprehensive_budget": (important & outside_cited) - pool_cited,
            "omitted_at_profile_budget": (important & pool_cited) - covered,
        }
        missing = important - covered
        if set().union(*misses.values()) != missing or sum(map(len, misses.values())) != len(missing):
            raise RuntimeError("Incomplete reading map omission accounting")
        results.append({"profile": profile["profile"], "word_count": profile["word_count"],
                        "word_cap": profile["word_cap"], "selected_claims": len(selected),
                        "cited_sentences": len(covered), "important_cited": len(important & covered),
                        "important_recall": len(important & covered) / len(important),
                        "other_cited": len(other & covered),
                        "unresolved_cited": len(unresolved & covered),
                        "new_important_ids": sorted(important & (covered - previous)),
                        "missed_important": {k: sorted(v) for k, v in misses.items()},
                        "chapters": [{"key": c["key"],
                                      "important_total": len(important & {s["id"] for s in c["sentences"]}),
                                      "important_cited": len(important & covered &
                                                             {s["id"] for s in c["sentences"]})}
                                     for c in source["chapters"]]})
        previous = covered
    rows = []
    for c in source["chapters"]:
        for s in c["sentences"]:
            key = s["id"]
            rows.append({"id": key, "chapter_key": c["key"], "source_sha256": c["sha256"],
                         "start": s["start"], "end": s["end"],
                         "salience": ("important" if key in important else
                                      "other" if key in other else "unresolved"),
                         "candidate_claim_ids": sorted(k for k, refs in claims.items() if key in refs),
                         "first_profile": first_level.get(key)})
    payload = {"schema": "book-deep-reading-evidence-map-v1", "work_id": work["work_id"],
               "source_bundle_digest": source["digest"], "claim_bundle_digest": bundle["digest"],
               "claim_review_digest": levels["review_digest"],
               "salience_review_digest": _digest({"bundle_digest": source["digest"],
                                                  "reviews": salience_reviews}),
               "multilevel_audit_digest": levels["audit_digest"], "risk_policy": risk_policy,
               "sentence_count": len(ids), "agreed_important": len(important),
               "agreed_other": len(other), "unresolved": len(unresolved),
               "resolved_fraction": (len(important) + len(other)) / len(ids),
               "profiles": results, "sentences": rows,
               "scope": "exact_citation_location_coverage_only",
               "reviewer_independence_verified": False, "semantic_verified": False,
               "summary_complete": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
