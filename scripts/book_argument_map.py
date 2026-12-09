"""Private reviewed argument graph CLI; no source or labels in CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import load_input, read_json, write_private
from src.books.argument_map import build_argument_map, prepare_argument_map
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.synthesis import PROFILES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    assemble = sub.add_parser("assemble")
    for cmd in (prepare, assemble):
        for name in ("input", "proposals", "out"):
            cmd.add_argument("--" + name, type=Path, required=True)
    for name in ("review-a", "review-b", "role-a", "role-b", "relation-a", "relation-b"):
        assemble.add_argument("--" + name, type=Path, required=True)
    assemble.add_argument("--profile", choices=tuple(PROFILES), default="standard")
    assemble.add_argument("--risk-policy", choices=RISK_POLICIES, default="fidelity_v3")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private argument map CLI is disabled in GitHub Actions")
    chapters, report, work = load_input(read_json(args.input))
    proposals = read_json(args.proposals)
    if not isinstance(proposals, dict) or set(proposals) != {"pairs", "concepts"}:
        raise ValueError("Invalid proposal file")
    if args.command == "prepare":
        result = prepare_argument_map(chapters, report, work, proposals["pairs"], proposals["concepts"])
    else:
        result = build_argument_map(chapters, report, work,
                                    [read_json(args.review_a), read_json(args.review_b)],
                                    [read_json(args.role_a), read_json(args.role_b)],
                                    proposals["pairs"], proposals["concepts"],
                                    [read_json(args.relation_a), read_json(args.relation_b)],
                                    profile=args.profile, risk_policy=args.risk_policy)
    write_private(args.out, result)
    print("Private argument map written locally.")


if __name__ == "__main__":
    main()
