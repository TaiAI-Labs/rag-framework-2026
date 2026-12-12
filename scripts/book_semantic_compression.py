"""CI compression comparison using one already loaded pinned reranker."""
import json
import time

from scripts.book_selection_challenge import TOPICS, FRESH_TOPICS, CAP, fixtures, score, aggregate
from src.books.abstractive import _parse
from src.books.semantic_selection import SemanticSelectionComparison
from src.core.book_intelligence import _spans, digest, analyze_book


def compare_compression(scorer):
    tokenizer = scorer.adapter.tokenizer

    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=False, truncation=False))

    engine = SemanticSelectionComparison(scorer, count)
    result = {"scope": "authored_semantic_compression_diagnostic",
              "unit_counter": "pinned_reranker_tokenizer", "semantic_verified": False,
              "production_approved": False, "scoring_shared": True}
    started = time.perf_counter()
    for name, topics in (("known", TOPICS), ("later_authored", FRESH_TOPICS)):
        by_mode = {"semantic_global": [], "hybrid_rrf": [], "semantic_partition": []}
        for chapter, important in fixtures(topics):
            spans = _spans(chapter, digest(chapter.text))
            if len(spans) != 6:
                raise ValueError("Invalid compression fixture boundaries")
            lookup = {span: i for i, span in enumerate(spans, 1)}
            baseline = analyze_book([chapter], sections_per_chapter=CAP)["chapters"][0]["outline"]
            common = {"id": chapter.key, "important_ids": list(important), "valid": False,
                      "first_k": score([1, 2, 3], important),
                      "lexical": score([lookup[e] for e in baseline], important)}
            request = json.dumps({"max_claims": CAP, "source_data": {
                "chapter_title": chapter.title, "text": chapter.text,
                "sentences": [{"id": i, "start": e.start, "end": e.end}
                              for i, e in enumerate(spans, 1)]}}, ensure_ascii=False)
            # Do not retry a failed shared scoring call.
            try:
                outputs = engine.compare(request, 256, include_partition=True)
                if engine.last_quarantined_ids:
                    raise ValueError("Unexpected quarantine in clean fixture")
            except (ValueError, TimeoutError) as exc:
                for mode in by_mode:
                    by_mode[mode].append(dict(common, error_type=type(exc).__name__))
                continue
            for mode, rows in by_mode.items():
                claims = _parse(outputs[mode], spans, CAP)
                if any(len(c.evidence) != 1 or c.text != c.evidence[0].text for c in claims):
                    raise ValueError("Nonliteral semantic selection")
                ids = [lookup[c.evidence[0]] for c in claims]
                if len(ids) != CAP:
                    raise ValueError("Unequal compression selection cap")
                measured = score(ids, important)
                measured["missed_important_ids"] = sorted(set(important) - set(ids))
                measured["partitions_covered"] = len({(i-1)//2 for i in ids})
                rows.append(dict(common, valid=True, **{mode: measured}))
        result[name] = {mode: aggregate(rows, topics=topics, candidate_key=mode)
                        for mode, rows in by_mode.items()}
    result.update(scored_pairs=engine.pairs, input_tokens=engine.tokens,
                  elapsed_ms=(time.perf_counter() - started) * 1000)
    result["passed"] = (engine.pairs == 48 and all(
        result[suite][mode]["passed"] for suite in ("known", "later_authored")
        for mode in ("semantic_global", "hybrid_rrf")))
    result["partition_diagnostic_passed"] = (engine.pairs == 48 and all(
        result[suite]["semantic_partition"]["passed"] for suite in ("known", "later_authored")))
    result["independent_holdout_verified"] = False
    return result
