"""Post-inference matched 64-token comparison on authored passages only."""
from itertools import combinations
import json

from scripts.book_selection_challenge import FRESH_TOPICS, CAP, fixtures, score
from src.books.abstractive import _units
from src.books.constrained_selection import render_selected_claims
from src.books.quarantine_validation import quarantine_request, validate_quarantined_completion
from src.core.book_intelligence import _spans, digest

LIMIT = 64
METHODS = ("model", "budgeted", "partitioned")


def matched_tight_budget(model_report, partition_report, count_units):
    cases = list(fixtures(FRESH_TOPICS))
    expected = {chapter.key for chapter, _ in cases}
    model_rows = model_report["cases"]
    lexical_rows = [row for row in partition_report["rows"]
                    if row["dataset"] == "prior_fresh" and row["cap"] == LIMIT]
    if (model_report.get("complete") is not True
            or model_report.get("output_cap") != LIMIT
            or partition_report.get("complete") is not True
            or len(model_rows) != len(expected)
            or {row["id"] for row in model_rows} != expected
            or len(lexical_rows) != 2 * len(expected)
            or {(row["id"], row["selector"]) for row in lexical_rows}
            != {(key, mode) for key in expected for mode in METHODS[1:]}):
        raise ValueError("Incomplete matched tight-budget coverage")
    model_by_id = {row["id"]: row for row in model_rows}
    lexical_by_id = {(row["id"], row["selector"]): row for row in lexical_rows}
    results = []
    for chapter, important in cases:
        spans = _spans(chapter, digest(chapter.text))
        request = json.dumps({"max_claims": CAP, "source_data": {
            "chapter_title": chapter.title, "text": chapter.text,
            "sentences": [{"id": i, "start": e.start, "end": e.end}
                          for i, e in enumerate(spans, 1)]}}, ensure_ascii=False)
        payload, blocked = quarantine_request(request)
        if blocked or len(spans) != 6:
            raise ValueError("Unexpected authored fixture boundary or quarantine")
        texts = {row["id"]: row["text"].strip()
                 for row in json.loads(payload)["source_sentences"]}
        feasible = {}
        for n in range(1, min(CAP, len(texts)) + 1):
            for ids in combinations(sorted(texts), n):
                if len({texts[i] for i in ids}) != n:
                    continue
                raw = render_selected_claims(payload, ids)
                units = _units(count_units, raw)
                if units <= LIMIT:
                    validate_quarantined_completion(request, raw, blocked, reject_placeholder=True)
                    feasible[ids] = units
        # Hindsight ceiling only: labels never enter a selector.
        ceiling = max((len(set(ids) & set(important)) for ids in feasible), default=0)
        row = {"id": chapter.key, "possible_hits": len(important),
               "feasible_subsets": len(feasible), "oracle_hits": ceiling}
        sources = {"model": model_by_id[chapter.key],
                   **{mode: lexical_by_id[(chapter.key, mode)] for mode in METHODS[1:]}}
        for method, observed in sources.items():
            if observed["valid"] is not True:
                row[method] = {"valid": False, "hits": 0, "units": 0}
                continue
            data = observed["model"] if method == "model" else observed
            ids = tuple(data["selected_ids"])
            if ids not in feasible:
                raise ValueError("Reported selection is not budget-feasible")
            measured = score(list(ids), important)
            if data["hits"] != measured["hits"]:
                raise ValueError("Reported selection hit mismatch")
            if method != "model" and data["output_units"] != feasible[ids]:
                raise ValueError("Reported selection token mismatch")
            row[method] = {**measured, "valid": True, "units": feasible[ids]}
        results.append(row)
    return {"scope": "post_inference_matched_authored_budget_diagnostic",
            "output_cap": LIMIT, "complete": True,
            "possible_hits": sum(r["possible_hits"] for r in results),
            "oracle_hits": sum(r["oracle_hits"] for r in results),
            "methods": {mode: {"valid": sum(r[mode]["valid"] for r in results),
                               "hits": sum(r[mode]["hits"] for r in results),
                               "units": sum(r[mode]["units"] for r in results)}
                        for mode in METHODS},
            "cases": results, "additional_model_calls": 0,
            "semantic_verified": False, "production_approved": False}
