"""Private cross-book relation CLI; keep source and reviews out of CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, load_input, read_json, write_private
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.cross_book_relations import compare_cross_book_relations, prepare_cross_book_relations
from src.books.synthesis import PROFILES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    compare = sub.add_parser("compare")
    for cmd in (prepare, compare):
        cmd.add_argument("--input", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
        cmd.add_argument("--profile", choices=tuple(PROFILES), default="standard")
        cmd.add_argument("--risk-policy", choices=RISK_POLICIES, default="fidelity_v3")
    for flag in ("claim-reviews", "topic-a", "topic-b", "relation-a", "relation-b"):
        compare.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private cross-book relation CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("works", "topics", "pairs"))
    entries = []
    for item in _list(source["works"], 8):
        chapters, report, work = load_input(item)
        entries.append({"chapters": chapters, "report": report, "work": work})
    options = {"profile": args.profile, "risk_policy": args.risk_policy}
    if args.command == "prepare":
        result = prepare_cross_book_relations(entries, source["topics"], source["pairs"], **options)
    else:
        result = compare_cross_book_relations(entries, source["topics"], source["pairs"],
                                              read_json(args.claim_reviews),
                                              [read_json(args.topic_a), read_json(args.topic_b)],
                                              [read_json(args.relation_a), read_json(args.relation_b)],
                                              **options)
    write_private(args.out, result)
    print("Private cross-book relation review written locally.")


if __name__ == "__main__":
    main()
