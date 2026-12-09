"""Build a locator-only review queue; never waive a secret scanner finding."""
import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath


def locator(item, history):
    if not isinstance(item, dict):
        raise ValueError("Invalid finding record")
    rule, file, line = (item.get(k) for k in ("RuleID", "File", "StartLine"))
    commit = item.get("Commit", "")
    if not isinstance(rule, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", rule):
        raise ValueError("Invalid finding rule")
    if not isinstance(file, str) or not re.fullmatch(r"[a-zA-Z0-9_./-]{1,512}", file):
        raise ValueError("Unsupported finding path")
    # Gitleaks dir scans the read-only checkout mounted at /repo. Only the
    # current-tree scanner may emit that exact absolute mount prefix.
    if not history and file.startswith("/repo/"):
        file = file[len("/repo/"):]
        if any(part in ("", ".", "..") for part in file.split("/")):
            raise ValueError("Unsafe finding path")
    if not file or PurePosixPath(file).is_absolute() or ".." in PurePosixPath(file).parts:
        raise ValueError("Unsafe finding path")
    if type(line) is not int or line < 1:
        raise ValueError("Invalid finding location")
    if history and (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit)):
        raise ValueError("Invalid historical commit")
    if not history:
        commit = ""
    row = {"rule": rule, "file": file, "line": line, "commit": commit,
           "scope": "history" if history else "current"}
    row["id"] = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
    return row


def inventory(history, current):
    """Consume scanner JSON; output only bounded metadata, never match/secret fields."""
    rows = {}
    for records, historical in ((history, True), (current, False)):
        if not isinstance(records, list) or len(records) > 10000:
            raise ValueError("Invalid scanner report")
        for item in records:
            row = locator(item, historical)
            rows[row["id"]] = row
    findings = sorted(rows.values(), key=lambda row: row["id"])
    digest = hashlib.sha256(json.dumps(findings, sort_keys=True).encode()).hexdigest()
    return {"schema": "secret-locator-review-v1", "digest": digest, "findings": findings,
            "history_count": len(history), "current_count": len(current),
            "unique_locators": len(findings), "review_required": bool(findings),
            "production_approved": False}


def review_template(report):
    return {"schema": "secret-owner-review-v1", "inventory_digest": report["digest"],
            "decisions": {row["id"]: {"status": "unreviewed"} for row in report["findings"]}}


def review_status(report, review):
    """Check coverage only; owner assertions never prove revocation or clear CI."""
    if not isinstance(review, dict) or set(review) != {"schema", "inventory_digest", "decisions"}:
        raise ValueError("Invalid owner review")
    if review["schema"] != "secret-owner-review-v1" or review["inventory_digest"] != report["digest"]:
        raise ValueError("Stale or unsupported owner review")
    decisions = review["decisions"]
    expected = {row["id"] for row in report["findings"]}
    if not isinstance(decisions, dict) or set(decisions) != expected:
        raise ValueError("Incomplete owner review")
    counts = {k: 0 for k in ("unreviewed", "suspected_credential", "revocation_declared",
                              "noncredential_declared")}
    for value in decisions.values():
        if not isinstance(value, dict) or set(value) != {"status"} or value["status"] not in counts:
            raise ValueError("Unsupported review decision")
        counts[value["status"]] += 1
    return {"inventory_digest": report["digest"], "counts": counts,
            "review_complete": not (counts["unreviewed"] or counts["suspected_credential"]),
            "revocation_verified": False, "scanner_gate_overridden": False,
            "production_approved": False}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=True)
        handle.write("\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", required=True)
    parser.add_argument("--current", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--template")
    parser.add_argument("--review")
    args = parser.parse_args()
    report = inventory(read(args.history), read(args.current))
    if args.review:
        report["owner_review"] = review_status(report, read(args.review))
    write(args.out, report)
    if args.template:
        write(args.template, review_template(report))
    print(json.dumps({k: report[k] for k in ("history_count", "current_count", "unique_locators",
                                             "review_required", "production_approved")}))


if __name__ == "__main__":
    main()
