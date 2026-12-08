"""Prepare and check private NLI reviewer handoff; never upload source data."""
import argparse
import json
from pathlib import Path

from scripts.book_claim_review import read_json, write_private, _record
from src.core.nli_independent_review import prepare_review, review_status

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ("evals/nli_vi_pilot_v1/pairs.jsonl", "evals/nli_vi_pilot_v1/calibration.jsonl",
         "evals/nli_vi_candidate_v2/pairs.jsonl", "evals/nli_vi_candidate_v3/pairs.jsonl")


def previous_cases():
    return [json.loads(line) for path in PRIOR for line in
            (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "status"):
        p = sub.add_parser(command)
        p.add_argument("--input", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        if command == "status":
            p.add_argument("--review-a", type=Path, required=True)
            p.add_argument("--review-b", type=Path, required=True)
    args = parser.parse_args(argv)
    data = _record(read_json(args.input), ("sources", "proposals"))
    prior = previous_cases()
    if args.command == "prepare":
        result = prepare_review(data["sources"], data["proposals"], prior)
    else:
        result = review_status(data["sources"], data["proposals"],
                               [read_json(args.review_a), read_json(args.review_b)], prior)
        result.pop("cases")
    write_private(args.out, result)
    print("Private NLI review output written locally.")


if __name__ == "__main__":
    main()
