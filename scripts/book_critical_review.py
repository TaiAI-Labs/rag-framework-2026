"""Private critical role review CLI; do not upload source or labels to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import load_input, read_json, write_private
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.critical_review import assemble_critical_review, prepare_critical_review
from src.books.synthesis import PROFILES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    assemble = sub.add_parser("assemble")
    for cmd in (prepare, assemble):
        cmd.add_argument("--input", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
    for name in ("review-a", "review-b", "role-a", "role-b"):
        assemble.add_argument("--" + name, type=Path, required=True)
    assemble.add_argument("--profile", choices=tuple(PROFILES), default="standard")
    assemble.add_argument("--risk-policy", choices=RISK_POLICIES, default="fidelity_v3")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private critical review CLI is disabled in GitHub Actions")
    chapters, report, work = load_input(read_json(args.input))
    if args.command == "prepare":
        result = prepare_critical_review(chapters, report, work)
    else:
        result = assemble_critical_review(chapters, report, work,
                                         [read_json(args.review_a), read_json(args.review_b)],
                                         [read_json(args.role_a), read_json(args.role_b)],
                                         profile=args.profile, risk_policy=args.risk_policy)
    write_private(args.out, result)
    print("Private critical review written locally.")


if __name__ == "__main__":
    main()
