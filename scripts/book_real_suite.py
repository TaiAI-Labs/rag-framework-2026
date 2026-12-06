"""Prepare and score a private multi-work review; never upload source to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, read_json, write_private
from src.books.real_book_suite import evaluate_real_book_suite, prepare_real_book_suite
from src.core.book_intelligence import BookChapter


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    score = commands.add_parser("score")
    for command in (prepare, score):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
    score.add_argument("--reviews", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private real-book suite CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("works",))
    entries = []
    for row in _list(source["works"], 8):
        _record(row, ("genre", "work", "chapters"))
        chapters = [BookChapter(**_record(c, ("key", "title", "text")))
                    for c in _list(row["chapters"], 16)]
        entries.append({**row, "chapters": chapters})
    result = (prepare_real_book_suite(entries) if args.command == "prepare"
              else evaluate_real_book_suite(entries, read_json(args.reviews)))
    write_private(args.out, result)
    print("Private real-book suite output written locally.")


if __name__ == "__main__":
    main()
