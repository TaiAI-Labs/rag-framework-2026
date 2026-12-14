"""Local-only budget review CLI; byte budgets, no model or external service."""
import argparse
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.budget_review import prepare_budget_review, compare_budget_review
from src.core.book_intelligence import BookChapter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    compare = sub.add_parser("compare")
    for command in (prepare, compare):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    compare.add_argument("--review-a", type=Path, required=True)
    compare.add_argument("--review-b", type=Path, required=True)
    args = parser.parse_args(argv)
    source = _record(read_json(args.input), ("work", "chapters"))
    chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                for c in _list(source["chapters"], 16)]
    work = source["work"]
    if args.command == "prepare":
        result = prepare_budget_review(chapters, work)
    else:
        reviews = [read_json(args.review_a), read_json(args.review_b)]
        result = compare_budget_review(chapters, work, reviews,
                                       lambda text: len(text.encode("utf-8")))
    write_private(args.out, result)
    print("Private budget review output written locally (UTF-8 bytes).")


if __name__ == "__main__":
    main()
