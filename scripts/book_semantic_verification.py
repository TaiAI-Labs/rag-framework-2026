"""Private opt-in semantic fidelity audit; no source text in the output."""
import argparse
import os
from pathlib import Path

from scripts.book_claim_review import load_input, read_json, write_private
from src.books.semantic_verification import audit_semantic_verification


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private verification CLI is disabled in GitHub Actions")
    chapters, report, work = load_input(read_json(args.input))
    write_private(args.out, audit_semantic_verification(chapters, report, work))
    print("Private verification audit written locally.")


if __name__ == "__main__":
    main()
