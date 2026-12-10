"""Private contextual quarantine audit; never upload review data to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.contextual_quarantine import compare_contextual_quarantine, prepare_contextual_review
from src.core.book_intelligence import BookChapter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    compare = commands.add_parser("compare")
    for command in (prepare, compare):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    compare.add_argument("--review-a", type=Path, required=True)
    compare.add_argument("--review-b", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private contextual review CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("work", "chapters"))
    chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                for c in _list(source["chapters"], 16)]
    if args.command == "prepare":
        result = prepare_contextual_review(chapters, source["work"])
    else:
        result = compare_contextual_quarantine(chapters, source["work"],
                                               [read_json(args.review_a), read_json(args.review_b)])
    write_private(args.out, result)
    print("Private contextual quarantine review written locally.")


if __name__ == "__main__":
    main()
