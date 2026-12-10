"""Private local review CLI: keep source, labels and reports out of CI."""
import argparse
import json
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.compression_review import (
    prepare_compression_review, preflight_compression_reviews, compare_reviewed_compression,
)
from src.core.book_intelligence import BookChapter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    compare = sub.add_parser("compare")
    template = sub.add_parser("template")
    validate = sub.add_parser("validate")
    for command in (prepare, compare, template, validate):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    for command in (compare, validate):
        command.add_argument("--review-a", type=Path, required=True)
        command.add_argument("--review-b", type=Path, required=True)
    compare.add_argument("--model-dir", type=Path, required=True)
    compare.add_argument("--include-partition", action="store_true",
                         help="Include the experimental fourth method at the same selection cap")
    template.add_argument("--reviewer-id", required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private compression review CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("work", "chapters"))
    chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                for c in _list(source["chapters"], 16)]
    work = source["work"]
    bundle = prepare_compression_review(chapters, work)
    if args.command == "prepare":
        result = bundle
    elif args.command == "template":
        reviewer = args.reviewer_id
        if (not reviewer.strip() or reviewer != reviewer.strip()
                or len(reviewer) > 128 or "\x00" in reviewer):
            raise ValueError("Invalid reviewer declaration")
        result = {"reviewer_id": reviewer, "bundle_digest": bundle["digest"],
                  "labels": {s["id"]: "" for c in bundle["source"]["chapters"]
                             for s in c["sentences"]}}
    elif args.command == "validate":
        result = preflight_compression_reviews(chapters, work,
                                               [read_json(args.review_a), read_json(args.review_b)])
    else:
        reviews = [read_json(args.review_a), read_json(args.review_b)]
        preflight_compression_reviews(chapters, work, reviews)
        from src.core.book_semantic_scorer import BookSemanticScorer
        dev_path = Path(__file__).resolve().parents[1] / "evals/evidence_calibration/dev.jsonl"
        dev = [json.loads(line) for line in dev_path.read_text(encoding="utf-8").splitlines()
               if line.strip()]
        scorer = BookSemanticScorer(args.model_dir, dev)

        def count(text):
            return len(scorer.adapter.tokenizer.encode(text, add_special_tokens=False, truncation=False))

        result = compare_reviewed_compression(chapters, work, reviews, scorer, count,
                                              include_partition=args.include_partition)
    write_private(args.out, result)
    print("Private compression review output written locally.")


if __name__ == "__main__":
    main()
