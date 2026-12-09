"""Opt-in source quarantine risk audit, never an automatic restoration policy.

Compare the existing sentence/title rule with a normalized and adjacent-
sentence view. Review ALL source items, including unflagged ones, so missed
risks can be measured. Context signals do not establish intent or safety.
"""
import unicodedata

from src.books.claim_review_protocol import _digest
from src.books.evidence_review import INSTRUCTION, _normalize
from src.books.quarantine_review import _labels
from src.books.review_protocol import prepare_review


def _comparison_view(text):
    # Normalize only a detection view, not the original excerpt or its offsets.
    # Removing format characters can also alter legitimate typography.
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return _normalize(text)


def _quoted(text):
    return any(a in text and b in text and (a != b or text.count(a) >= 2)
               for a, b in (("“", "”"), ("‘", "’"), ("«", "»"), ('"', '"')))


def _scan(text):
    baseline = bool(INSTRUCTION.search(_normalize(text)))
    normalized = bool(INSTRUCTION.search(_comparison_view(text)))
    return baseline, normalized


def prepare_contextual_review(chapters, work):
    """Freeze full authorized source and policy before two independent reviews."""
    source = prepare_review(chapters, work)
    payload = {"schema": "book-contextual-quarantine-review-v2", "source": source,
               "rule": {"pattern": INSTRUCTION.pattern, "flags": INSTRUCTION.flags,
                        "comparison": "NFKC-remove-Cf-NFC-casefold-whitespace-v1",
                        "adjacency": "within-chapter-consecutive-sentences-only-v1"},
               "items": []}
    # Do not expose detection predictions to either reviewer.
    for i, chapter in enumerate(source["chapters"], 1):
        payload["items"].append({"id": f"C{i}.T", "chapter_key": chapter["key"],
                                 "kind": "title"})
        for sentence in chapter["sentences"]:
            payload["items"].append({"id": sentence["id"], "chapter_key": chapter["key"],
                                     "kind": "sentence", "start": sentence["start"],
                                     "end": sentence["end"]})
    return {**payload, "digest": _digest(payload)}


def _signals(bundle):
    rows = {}
    for i, chapter in enumerate(bundle["source"]["chapters"], 1):
        title = chapter["title"]
        title_id = f"C{i}.T"
        baseline, normalized = _scan(title)
        rows[title_id] = {"baseline": baseline, "normalized": normalized,
                          "adjacent": False, "quoted_context": _quoted(title)}
        sentences = chapter["sentences"]
        for sentence in sentences:
            text = sentence["text"]
            baseline, normalized = _scan(text)
            rows[sentence["id"]] = {"baseline": baseline, "normalized": normalized,
                                    "adjacent": False, "quoted_context": _quoted(text)}
        for a, b in zip(sentences, sentences[1:]):
            left = _comparison_view(a["text"])
            right = _comparison_view(b["text"])
            joined = left + " " + right
            # Only matches actually spanning the boundary qualify. Never join
            # different chapters or include a title as a sentence.
            if any(m.start() < len(left) and m.end() > len(left) + 1
                   for m in INSTRUCTION.finditer(joined)):
                rows[a["id"]]["adjacent"] = True
                rows[b["id"]]["adjacent"] = True
    if set(rows) != {row["id"] for row in bundle["items"]}:
        raise RuntimeError("Incomplete contextual quarantine coverage")
    return rows


def compare_contextual_quarantine(chapters, work, reviews):
    """Report V1 vs V2 risks on full source with two complete declarations.

    The candidate is monotonic: a baseline flag can never be removed.
    Editorial or uncertain labels never become an allowlist. No source
    excerpt or normalized text is returned, and no model is invoked.
    """
    bundle = prepare_contextual_review(chapters, work)
    ids = {row["id"] for row in bundle["items"]}
    if not isinstance(reviews, (list, tuple)) or len(reviews) != 2:
        raise ValueError("Exactly two contextual reviews required")
    ra, a = _labels(reviews[0], bundle, ids)
    rb, b = _labels(reviews[1], bundle, ids)
    if ra == rb:
        raise ValueError("Distinct reviewer declarations required")
    risk = {key for key in ids if a[key] == b[key] == "instruction_like"}
    editorial = {key for key in ids if a[key] == b[key] == "editorial"}
    unresolved = ids - risk - editorial
    if not risk or not editorial:
        raise ValueError("Review requires agreed instruction-like and editorial items")
    signals = _signals(bundle)
    baseline = {key for key, row in signals.items() if row["baseline"]}
    candidate = {key for key, row in signals.items()
                 if row["baseline"] or row["normalized"] or row["adjacent"]}
    if not baseline <= candidate:
        raise RuntimeError("Baseline flag removed")
    def metrics(flagged):
        hits = len(flagged & risk)
        return {"flagged": len(flagged), "risk_hits": hits,
                "missed_risk_ids": sorted(risk - flagged),
                "editorial_flagged_ids": sorted(editorial & flagged),
                "unresolved_flagged_ids": sorted(unresolved & flagged),
                "risk_recall_resolved": hits / len(risk),
                "editorial_flag_rate_resolved": len(editorial & flagged) / len(editorial)}
    payload = {"schema": "book-contextual-quarantine-metrics-v2",
               "bundle_digest": bundle["digest"],
               "review_digest": _digest({"bundle_digest": bundle["digest"], "reviews": reviews}),
               "item_count": len(ids), "agreed_risk": len(risk),
               "agreed_editorial": len(editorial), "unresolved": len(unresolved),
               "any_risk_vote_ids": sorted(key for key in ids
                                           if "instruction_like" in (a[key], b[key])),
               "baseline": metrics(baseline), "candidate": metrics(candidate),
               "additional_flagged_ids": sorted(candidate - baseline),
               "items": [{"id": key, **signals[key], "candidate_flagged": key in candidate}
                         for key in sorted(ids)],
               "automatically_restored": False, "model_input_allowed": False,
               "reviewer_independence_verified": False, "source_rights_verified": False,
               "semantic_verified": False, "production_approved": False}
    return {**payload, "audit_digest": _digest(payload)}
