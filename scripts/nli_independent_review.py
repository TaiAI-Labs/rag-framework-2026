"""Prepare and check private NLI reviewer handoff; never upload source data."""
import argparse
import json
import os
from pathlib import Path

from scripts.book_claim_review import read_json, write_private, _record
from src.core.nli_independent_review import prepare_review, review_status, compare_reviewed

ROOT = Path(__file__).resolve().parents[1]
PRIOR = ("evals/nli_vi_pilot_v1/pairs.jsonl", "evals/nli_vi_pilot_v1/calibration.jsonl",
         "evals/nli_vi_candidate_v2/pairs.jsonl", "evals/nli_vi_candidate_v3/pairs.jsonl")


def previous_cases():
    return [json.loads(line) for path in PRIOR for line in
            (ROOT / path).read_text(encoding="utf-8").splitlines() if line.strip()]


BASELINE_REVISION = "704310ca0bb8eb15bca150fc1e11083cd423dd02"
CANDIDATE_REVISION = "08e97d4626c80790e50f75da74ed1fecfda644af"


def score_private(data, reviews, prior, baseline_path, candidate_path):
    """Run the two fixed models locally, with no source or label upload."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        raise RuntimeError("Private NLI scoring is not allowed in GitHub Actions")
    status = review_status(data["sources"], data["proposals"], reviews, prior)
    if not status["ready"]:
        raise ValueError("NLI review not ready")
    paths = {"baseline": Path(baseline_path).resolve(strict=True),
             "candidate": Path(candidate_path).resolve(strict=True)}
    revisions = {"baseline": BASELINE_REVISION, "candidate": CANDIDATE_REVISION}
    if any(paths[name].name != rev for name, rev in revisions.items()):
        raise ValueError("Unexpected NLI snapshot revision for role")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", RAG_DISABLE_DOTENV="1",
                      TOKENIZERS_PARALLELISM="false")
    from scripts.benchmark_nli_candidate import score_pairs, verify_candidate_path
    from src.core.nli_model_manifest import candidate_manifest

    # Verify both complete inventories before starting either inference.
    for path in paths.values():
        verify_candidate_path(path, "deberta-v2")
    import torch
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    timings = {}

    def scorer(name):
        def run(pairs):
            logits, timing = score_pairs(paths[name], pairs, "deberta-v2")
            timings[name] = timing
            return logits
        return run

    result = compare_reviewed(data["sources"], data["proposals"], reviews,
                              {name: scorer(name) for name in revisions}, prior)
    result.update(model_identity_verified=True, model_revisions=revisions,
                  asset_manifests={name: candidate_manifest(rev)
                                   for name, rev in revisions.items()},
                  timing=timings, scope="private_locked_nli_comparison",
                  production_approved=False)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "status", "score"):
        p = sub.add_parser(command)
        p.add_argument("--input", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True)
        if command in ("status", "score"):
            p.add_argument("--review-a", type=Path, required=True)
            p.add_argument("--review-b", type=Path, required=True)
        if command == "score":
            p.add_argument("--baseline-snapshot", type=Path, required=True)
            p.add_argument("--candidate-snapshot", type=Path, required=True)
    args = parser.parse_args(argv)
    data = _record(read_json(args.input), ("sources", "proposals"))
    prior = previous_cases()
    if args.command == "prepare":
        result = prepare_review(data["sources"], data["proposals"], prior)
    elif args.command == "status":
        result = review_status(data["sources"], data["proposals"],
                               [read_json(args.review_a), read_json(args.review_b)], prior)
        result.pop("cases")
    else:
        if args.out.exists() or args.out.is_symlink():
            raise FileExistsError("Private output already exists")
        result = score_private(data, [read_json(args.review_a), read_json(args.review_b)],
                               prior, args.baseline_snapshot, args.candidate_snapshot)
    write_private(args.out, result)
    print("Private NLI review output written locally.")
    return int(args.command == "score" and not result["candidate_screen_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
