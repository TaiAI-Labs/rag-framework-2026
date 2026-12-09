"""Private multi-book topic review; do not upload source or reviews to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, load_input, read_json, write_private
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.cross_book_review import compare_reviewed_works, prepare_cross_book_review
from src.books.synthesis import PROFILES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    compare = sub.add_parser("compare")
    for command in (prepare, compare):
        command.add_argument("--input", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
        command.add_argument("--profile", choices=tuple(PROFILES), default="standard")
        command.add_argument("--risk-policy", choices=RISK_POLICIES, default="fidelity_v3")
    compare.add_argument("--claim-reviews", type=Path, required=True)
    compare.add_argument("--topic-a", type=Path, required=True)
    compare.add_argument("--topic-b", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private cross-book CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("works", "topics"))
    entries = []
    for item in _list(source["works"], 8):
        chapters, report, work = load_input(item)
        entries.append({"chapters": chapters, "report": report, "work": work})
    options = {"profile": args.profile, "risk_policy": args.risk_policy}
    if args.command == "prepare":
        result = prepare_cross_book_review(entries, source["topics"], **options)
    else:
        result = compare_reviewed_works(entries, source["topics"], read_json(args.claim_reviews),
                                        [read_json(args.topic_a), read_json(args.topic_b)], **options)
    write_private(args.out, result)
    print("Private cross-book review written locally.")


if __name__ == "__main__":
    main()
