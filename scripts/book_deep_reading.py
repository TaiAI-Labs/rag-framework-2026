"""Private reading evidence map; keep source and review labels outside CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import load_input, read_json, write_private
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.deep_reading_evidence import build_deep_reading_map


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "review-a", "review-b", "salience-a", "salience-b", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--risk-policy", choices=RISK_POLICIES, default="baseline")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private deep reading CLI is disabled in GitHub Actions")
    chapters, report, work = load_input(read_json(args.input))
    result = build_deep_reading_map(chapters, report, work,
                                   [read_json(args.review_a), read_json(args.review_b)],
                                   [read_json(args.salience_a), read_json(args.salience_b)],
                                   risk_policy=args.risk_policy)
    write_private(args.out, result)
    print("Private reading evidence map written locally.")


if __name__ == "__main__":
    main()
