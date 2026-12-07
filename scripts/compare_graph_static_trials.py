"""Summarize fixed paired scale trials. Functional gate, advisory performance."""
import argparse
import json
import math
from pathlib import Path
from statistics import median


def summarize(root):
    rows = {}
    for arm in ("baseline", "candidate"):
        for round_id in range(1, 4):
            path = root / f"{arm}-{round_id}.jsonl"
            trials = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                      if line.strip()]
            if len(trials) != 2:
                raise ValueError("Incomplete paired trial")
            for trial, expected in zip(trials, ((64, 32, 240), (256, 128, 1000)), strict=True):
                nodes, edges, queries = expected
                if (trial["nodes"], trial["edges"], trial["queries"]) != expected or trial["mismatches"] != 0:
                    raise ValueError("Graph parity or workload mismatch")
                for mode in ("ram", "disk"):
                    timings = trial["timings"][mode]
                    for key in ("setup_seconds", "query_seconds"):
                        v = timings[key]
                        if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
                            raise ValueError("Invalid timing")
                    rows.setdefault((nodes, mode, arm), []).append(timings)
    results = []
    for nodes in (64, 256):
        for mode in ("ram", "disk"):
            base = rows[(nodes, mode, "baseline")]
            new = rows[(nodes, mode, "candidate")]
            result = {"nodes": nodes, "mode": mode}
            for metric in ("setup_seconds", "query_seconds"):
                a = [r[metric] for r in base]
                b = [r[metric] for r in new]
                result[metric] = {"baseline_median": median(a), "candidate_median": median(b),
                                  "paired_ratio_median": median(y / x for x, y in zip(a, b, strict=True))}
            results.append(result)
    return {"scope": "same_runner_authored_synthetic_alternating_trials",
            "rounds": 3, "queries_per_arm": 3720, "mismatches": 0,
            "performance_advisory_only": True, "production_approved": False, "results": results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    result = summarize(args.root)
    data = json.dumps(result, indent=2, allow_nan=False)
    (args.root / "summary.json").write_text(data, encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
