"""Private multi-level reviewed summary CLI; no source uploads to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import load_input, read_json, write_private
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.multilevel_summary import build_multilevel_summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--review-a", type=Path, required=True)
    parser.add_argument("--review-b", type=Path, required=True)
    parser.add_argument("--risk-policy", choices=RISK_POLICIES, default="baseline")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private multilevel summary CLI is disabled in GitHub Actions")
    chapters, report, work = load_input(read_json(args.input))
    result = build_multilevel_summary(chapters, report, work,
                                      [read_json(args.review_a), read_json(args.review_b)],
                                      risk_policy=args.risk_policy)
    write_private(args.out, result)
    print("Private multilevel summary written locally.")


if __name__ == "__main__":
    main()
