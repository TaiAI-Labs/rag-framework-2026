"""Offline operator CLI; never send private source or review labels to CI."""
import argparse
import json
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.review_protocol import prepare_review
from src.books.semantic_salience_review import evaluate_semantic_salience
from src.core.book_intelligence import BookChapter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    score = sub.add_parser("score")
    for command in (prepare, score):
        command.add_argument("--source", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    score.add_argument("--review-a", type=Path, required=True)
    score.add_argument("--review-b", type=Path, required=True)
    score.add_argument("--model-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private review CLI is disabled in GitHub Actions")
    source = _record(read_json(args.source), ("work", "chapters"))
    chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                for c in _list(source["chapters"], 16)]
    bundle = prepare_review(chapters, source["work"])
    if any(not 4 <= len(c["sentences"]) <= 16 for c in bundle["chapters"]):
        raise ValueError("Each frozen excerpt must have 4–16 sentences")
    if args.command == "prepare":
        result = bundle
    else:
        from src.core.book_semantic_scorer import BookSemanticScorer
        dev = [json.loads(line) for line in
               Path("evals/evidence_calibration/dev.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
        reviews = [read_json(args.review_a), read_json(args.review_b)]
        scorer = BookSemanticScorer(args.model_dir, dev)

        def count(text):
            return len(scorer.adapter.tokenizer.encode(text, add_special_tokens=False,
                                                       truncation=False))

        result = evaluate_semantic_salience(chapters, source["work"], reviews, scorer, count)
    write_private(args.out, result)
    print("Private salience review output written locally.")


if __name__ == "__main__":
    main()
