"""Private multi-work graph CLI; never upload books or review labels to CI."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import _list, _record, load_input, read_json, write_private
from src.books.book_knowledge_graph import build_book_graph, prepare_book_graph
from src.books.claim_review_protocol import RISK_POLICIES
from src.books.synthesis import PROFILES


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    build = commands.add_parser("build")
    for cmd in (prepare, build):
        cmd.add_argument("--input", type=Path, required=True)
        cmd.add_argument("--out", type=Path, required=True)
        cmd.add_argument("--profile", choices=tuple(PROFILES), default="standard")
        cmd.add_argument("--risk-policy", choices=RISK_POLICIES, default="fidelity_v3")
    build.add_argument("--reviews", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private book graph CLI is disabled in GitHub Actions")
    source = _record(read_json(args.input), ("works", "concepts"))
    entries = []
    for row in _list(source["works"], 8):
        _record(row, ("work", "chapters", "report", "pairs"))
        chapters, report, work = load_input({k: row[k] for k in ("work", "chapters", "report")})
        entries.append({"chapters": chapters, "report": report, "work": work, "pairs": row["pairs"]})
    options = {"profile": args.profile, "risk_policy": args.risk_policy}
    if args.command == "prepare":
        result = prepare_book_graph(entries, source["concepts"], **options)
    else:
        result = build_book_graph(entries, source["concepts"], read_json(args.reviews), **options)
    write_private(args.out, result)
    print("Private book knowledge graph written locally.")


if __name__ == "__main__":
    main()
