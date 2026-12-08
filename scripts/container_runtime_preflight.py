"""Fail-closed summary of isolated runtime preflight, not release acceptance."""
import argparse
import json
from pathlib import Path


def summarize(root):
    results = []
    for arm, os_family in (("trixie", "debian"), ("ubuntu", "ubuntu")):
        for scope in ("image", "rootfs"):
            prefix = root / f"{arm}-{scope}"
            report = json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8"))
            status = int(prefix.with_suffix(".status").read_text(encoding="utf-8").strip())
            if status not in (0, 1):
                raise ValueError("Scanner execution error")
            targets = report.get("Results")
            if not isinstance(targets, list) or not any(
                    target.get("Class") == "os-pkgs" and target.get("Type") == os_family
                    for target in targets):
                raise ValueError("Missing expected OS inventory")
            findings = [v for target in targets for v in (target.get("Vulnerabilities") or [])]
            if any(not isinstance(v.get("VulnerabilityID"), str)
                   or not v["VulnerabilityID"]
                   or v.get("Severity") not in ("HIGH", "CRITICAL") for v in findings):
                raise ValueError("Unexpected vulnerability record")
            if bool(findings) != bool(status):
                raise ValueError("Scanner result and exit status disagree")
            ids = sorted({v["VulnerabilityID"] for v in findings})
            results.append({"arm": arm, "scope": scope, "os": os_family,
                            "status": status, "distinct_ids": len(ids), "ids": ids,
                            "package_findings": len(findings),
                            "without_listed_fix": len({v["VulnerabilityID"] for v in findings
                                                       if not v.get("FixedVersion")})})
    return {"scope": "minimal_os_python_runtime_only", "results": results,
            "candidate_preflight_passed": all(r["status"] == 0 for r in results if r["arm"] == "ubuntu"),
            "both_arms_clean": all(r["status"] == 0 for r in results),
            "full_application_built": False, "production_approved": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    report = summarize(args.root)
    data = json.dumps(report, indent=2, allow_nan=False)
    (args.root / "summary.json").write_text(data, encoding="utf-8")
    print(data)
    return int(not report["both_arms_clean"])


if __name__ == "__main__":
    raise SystemExit(main())
