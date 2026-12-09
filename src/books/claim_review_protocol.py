"""Local two-reader evaluation of generated claims against authorized sources.

No inference, automatic entailment, release approval, or identity authentication.
Reviewer labels are declarations; independence and source rights must be
confirmed by the operator. Keep bundles and labels private.
"""
from hashlib import sha256
import json
import unicodedata

from src.books.synthesis import _validated_candidates


LABELS = frozenset(("supported", "contradicted", "insufficient", "instruction_like", "uncertain"))
MAX_REVIEW_CLAIMS = 512
RISK_POLICIES = ("baseline", "fidelity_v3")


def _digest(payload):
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(encoded).hexdigest()


def prepare_claim_review(chapters, report, work):
    """Freeze validated claims, exact cited spans and full authorized chapter context.

    No heuristic risk flags or other reviewer labels are exposed to the readers.
    This is a separate semantic-review protocol, not the extractive salience review.
    """
    required = {"work_id", "title", "edition", "source_url", "rights_basis"}
    if (not isinstance(work, dict) or set(work) != required
            or any(not isinstance(v, str) or not v.strip() or len(v) > 2048 or "\x00" in v
                   for v in work.values())):
        raise ValueError("Invalid work declaration")
    groups, total, _ = _validated_candidates(chapters, report)
    if not 1 <= total <= MAX_REVIEW_CLAIMS:
        raise ValueError("Claim review budget exceeded; use a separate authorized review excerpt")
    generator_id = report.get("generator_id")
    if (not isinstance(generator_id, str) or not generator_id.strip()
            or len(generator_id) > 128 or "\x00" in generator_id):
        raise ValueError("Invalid generator declaration")
    records = []
    for index, (chapter, candidates) in enumerate(zip(chapters, groups), 1):
        rows = []
        for n, (window_index, claim, _) in enumerate(candidates, 1):
            window = report["windows"][window_index]
            rows.append({"id": f"C{index}.K{n}", "text": claim.text,
                         "window_start": window["start"], "window_end": window["end"],
                         "evidence": [{"start": e.start, "end": e.end, "text": e.text}
                                      for e in claim.evidence]})
        records.append({"key": chapter.key, "title": chapter.title,
                        "source_sha256": sha256(chapter.text.encode("utf-8")).hexdigest(),
                        "text": chapter.text, "claims": rows})
    payload = {"schema": "book-claim-review-v1", "work": dict(work),
               "generator_id": generator_id, "chapters": records}
    return {**payload, "digest": _digest(payload)}


def _labels(review, bundle, ids):
    if not isinstance(review, dict) or set(review) != {"reviewer_id", "bundle_digest", "labels"}:
        raise ValueError("Invalid claim review")
    reviewer = review["reviewer_id"]
    if (not isinstance(reviewer, str) or not reviewer.strip() or reviewer != reviewer.strip()
            or len(reviewer) > 128 or any(ord(c) < 32 for c in reviewer)):
        raise ValueError("Invalid reviewer declaration")
    if review["bundle_digest"] != bundle["digest"]:
        raise ValueError("Stale claim review digest")
    labels = review["labels"]
    if (not isinstance(labels, dict) or set(labels) != ids
            or any(not isinstance(v, str) or v not in LABELS for v in labels.values())):
        raise ValueError("Incomplete or invalid claim labels")
    return unicodedata.normalize("NFKC", reviewer).casefold(), labels


def evaluate_claim_review(chapters, report, work, reviews):
    """Rebuild the source-bound bundle; score unanimous, resolved judgments only.

    The conservative supported fraction uses ALL claims in the denominator.
    Disagreement and uncertainty are unresolved, never credited as support.
    A risk label by either reviewer is counted separately for adjudication.
    This does not establish identity, independence, salience, completeness,
    truth outside the book, or permission to publish.
    """
    bundle = prepare_claim_review(chapters, report, work)
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Exactly two claim reviews required")
    ids = {r["id"] for c in bundle["chapters"] for r in c["claims"]}
    r1, a = _labels(reviews[0], bundle, ids)
    r2, b = _labels(reviews[1], bundle, ids)
    if r1 == r2:
        raise ValueError("Distinct reviewer declarations required")
    counts = {k: 0 for k in ("supported", "contradicted", "insufficient", "instruction_like", "unresolved")}
    unresolved = []
    risk = []
    for key in sorted(ids):
        if a[key] == b[key] and a[key] != "uncertain":
            counts[a[key]] += 1
        else:
            counts["unresolved"] += 1
            unresolved.append(key)
        if a[key] in ("contradicted", "instruction_like") or b[key] in ("contradicted", "instruction_like"):
            risk.append(key)
    total = len(ids)
    return {"schema": "book-claim-review-metrics-v1", "bundle_digest": bundle["digest"],
            "work_id": work["work_id"], "generator_id": bundle["generator_id"],
            "claim_count": total, "consensus": counts,
            "conservative_supported_fraction": counts["supported"]/total,
            "resolved_fraction": (total-counts["unresolved"])/total,
            "exact_label_agreement": sum(a[k] == b[k] for k in ids)/total,
            "unresolved_ids": tuple(unresolved), "risk_ids": tuple(risk),
            "reviewer_independence_verified": False, "production_approved": False,
            "semantic_verified": False}


def assemble_reviewed_candidates(chapters, report, work, reviews, *, profile="standard",
                                 risk_policy="baseline"):
    """Assemble a private draft from unanimous declared support, not verified truth.

    Rebuild the original bundle and validate both review declarations. Exclude
    all non-unanimously-supported claims and all deterministic risk flags.
    Preserve original citations and identifiers; never rewrite claims or invoke
    a model. The explicit fidelity_v3 policy additionally blocks every V3
    warning, even with unanimous support. Baseline behavior remains available.
    A complete review is not proof of complete summary coverage.
    """
    from src.books.evidence_review import review_candidates
    from src.books.synthesis import PROFILES
    from src.core.book_intelligence import words

    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Invalid summary profile")
    if not isinstance(risk_policy, str) or risk_policy not in RISK_POLICIES:
        raise ValueError("Invalid draft risk policy")
    metrics = evaluate_claim_review(chapters, report, work, reviews)
    bundle = prepare_claim_review(chapters, report, work)
    ids = {r["id"] for c in bundle["chapters"] for r in c["claims"]}
    _, a = _labels(reviews[0], bundle, ids)
    _, b = _labels(reviews[1], bundle, ids)
    risk = review_candidates(chapters, report)
    risk_rows = iter(risk["claims"])
    audit = None
    if risk_policy == "fidelity_v3":
        from src.books.semantic_verification import audit_semantic_verification

        audit = audit_semantic_verification(chapters, report, work)
        if audit["bundle_digest"] != bundle["digest"] or audit["claim_count"] != len(ids):
            raise ValueError("Fidelity audit source mismatch")
    extended_rows = iter(audit["claims"]) if audit is not None else None
    eligible = []
    excluded = []
    for chapter in bundle["chapters"]:
        group = []
        for row in chapter["claims"]:
            checked = next(risk_rows, None)
            if (checked is None or checked["chapter_key"] != chapter["key"]
                    or checked["claim"].text != row["text"]
                    or [{"start": e.start, "end": e.end, "text": e.text}
                        for e in checked["claim"].evidence] != row["evidence"]):
                raise ValueError("Review risk accounting mismatch")
            reasons = []
            if a[row["id"]] != "supported" or b[row["id"]] != "supported":
                reasons.append("not_unanimously_supported")
            flags = list(checked["flags"])
            if extended_rows is not None:
                extended = next(extended_rows, None)
                if (extended is None or extended["id"] != row["id"]
                        or extended["chapter_key"] != chapter["key"]
                        or extended["source_sha256"] != chapter["source_sha256"]
                        or extended["citation_offsets"] != [[e["start"], e["end"]] for e in row["evidence"]]
                        or extended["baseline_flags"] != flags):
                    raise ValueError("Fidelity audit claim accounting mismatch")
                flags += extended["additional_flags"]
            if flags:
                reasons.append("deterministic_risk_flag")
            if reasons:
                excluded.append({"id": row["id"], "reasons": reasons, "risk_flags": flags})
            else:
                group.append(row)
        eligible.append(group)
    if next(risk_rows, None) is not None:
        raise ValueError("Review risk accounting mismatch")
    if extended_rows is not None and next(extended_rows, None) is not None:
        raise ValueError("Fidelity audit claim accounting mismatch")

    selected = [[] for _ in eligible]
    budget_omitted = []
    used = 0
    cap = PROFILES[profile]
    active = [i for i, group in enumerate(eligible) if group]
    rank = 0
    while active:
        following = []
        for index in active:
            row = eligible[index][rank]
            count = len(words(row["text"]))
            if used + count <= cap:
                selected[index].append(row)
                used += count
            else:
                budget_omitted.append(row["id"])
            if rank + 1 < len(eligible[index]):
                following.append(index)
        active = following
        rank += 1
    total = sum(map(len, selected))
    eligible_total = sum(map(len, eligible))
    if total + len(budget_omitted) != eligible_total or eligible_total + len(excluded) != len(ids):
        raise RuntimeError("Incomplete reviewed assembly accounting")
    policy_metadata = {} if audit is None else {
        "risk_policy": risk_policy, "fidelity_audit_digest": audit["audit_digest"],
        "fidelity_flagged_claims": audit["extended_flagged"],
        "fidelity_newly_flagged_claims": audit["newly_flagged"],
    }
    return {"schema": "book-reviewed-draft-v1", "profile": profile, **policy_metadata,
            "word_cap": cap, "word_count": used,
            "status": "draft" if total else "no_selected_claims",
            "bundle_digest": bundle["digest"],
            "review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": reviews}),
            "work_id": work["work_id"], "generator_id": bundle["generator_id"],
            "candidate_source_accounted": True, "summary_complete": False,
            "reviewer_independence_verified": False, "semantic_verified": False,
            "production_approved": False, "claim_count": len(ids),
            "eligible_claims": eligible_total, "selected_claims": total,
            "excluded_claims": excluded, "budget_omitted_ids": budget_omitted,
            "omitted_chapters": [c["key"] for c, rows in zip(bundle["chapters"], selected) if not rows],
            "review_metrics": metrics,
            "chapters": [{"key": c["key"], "title": c["title"],
                          "source_sha256": c["source_sha256"], "claims": rows}
                         for c, rows in zip(bundle["chapters"], selected)]}


def evaluate_reviewed_coverage(chapters, report, work, claim_reviews, salience_reviews,
                               *, profile="standard", risk_policy="baseline"):
    """Measure exact cited-sentence coverage, not semantic key-point recall.

    Bind independent salience declarations to the same work and original
    chapter text. Rebuild the draft from the original candidate report and
    both claim reviews; never accept a caller-supplied selected draft.
    Uncertain and disputed sentence labels are reported separately.
    """
    from src.books.review_protocol import prepare_review, _labels as salience_labels

    source = prepare_review(chapters, work)
    ids = {s["id"] for c in source["chapters"] for s in c["sentences"]}
    if not isinstance(salience_reviews, (list, tuple)) or len(salience_reviews) != 2:
        raise ValueError("Exactly two salience reviews required")
    r1, a = salience_labels(salience_reviews[0], source, ids)
    r2, b = salience_labels(salience_reviews[1], source, ids)
    if unicodedata.normalize("NFKC", r1).casefold() == unicodedata.normalize("NFKC", r2).casefold():
        raise ValueError("Distinct salience reviewer declarations required")
    important = {k for k in ids if a[k] == b[k] == "important"}
    other = {k for k in ids if a[k] == b[k] == "other"}
    unresolved = ids - important - other
    if not important or not other:
        raise ValueError("Coverage requires agreed important and other sentences")
    draft = assemble_reviewed_candidates(chapters, report, work, claim_reviews,
                                         profile=profile, risk_policy=risk_policy)
    bundle = prepare_claim_review(chapters, report, work)
    lookup = {(c["key"], c["sha256"], s["start"], s["end"], s["text"]): s["id"]
              for c in source["chapters"] for s in c["sentences"]}

    def cited(records):
        result = set()
        for c in records:
            for claim in c["claims"]:
                for e in claim["evidence"]:
                    key = (c["key"], c["source_sha256"], e["start"], e["end"], e["text"])
                    if key not in lookup:
                        raise ValueError("Coverage evidence mismatch")
                    result.add(lookup[key])
        return result

    all_cited = cited(bundle["chapters"])
    selected = cited(draft["chapters"])
    if not selected <= all_cited:
        raise ValueError("Coverage selection mismatch")

    def metrics(population):
        imp = important & population
        sel = selected & population
        return {"sentences": len(population), "agreed_important": len(imp),
                "agreed_other": len(other & population),
                "unresolved": len(unresolved & population),
                "candidate_cited_important": len(all_cited & imp),
                "selected_cited_important": len(sel & imp),
                "candidate_citation_recall": len(all_cited & imp)/len(imp) if imp else None,
                "selected_citation_recall": len(sel & imp)/len(imp) if imp else None,
                "selected_unique_sentences": len(sel),
                "selected_other": len(sel & other),
                "selected_unresolved": len(sel & unresolved),
                "never_cited_important_ids": sorted(imp - all_cited),
                "not_selected_important_ids": sorted((imp & all_cited) - sel)}

    policy_metadata = {} if risk_policy == "baseline" else {
        "risk_policy": risk_policy, "fidelity_audit_digest": draft["fidelity_audit_digest"],
        "fidelity_flagged_claims": draft["fidelity_flagged_claims"],
        "fidelity_newly_flagged_claims": draft["fidelity_newly_flagged_claims"],
    }
    return {"schema": "book-reviewed-citation-coverage-v1", **policy_metadata,
            "scope": "exact_citation_location_coverage_only", "profile": profile,
            "work_id": work["work_id"], "claim_bundle_digest": bundle["digest"],
            "claim_review_digest": draft["review_digest"], "salience_bundle_digest": source["digest"],
            "salience_review_digest": _digest({"bundle_digest": source["digest"], "reviews": salience_reviews}),
            "resolved_fraction": (len(important) + len(other))/len(ids),
            "selected_claims": draft["selected_claims"], "word_count": draft["word_count"],
            "overall": metrics(ids),
            "chapters": [{"key": c["key"], **metrics({s["id"] for s in c["sentences"]})}
                         for c in source["chapters"]],
            "reviewer_independence_verified": False, "semantic_verified": False,
            "summary_complete": False, "production_approved": False}
