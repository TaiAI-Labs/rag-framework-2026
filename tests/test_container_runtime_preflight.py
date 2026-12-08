import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.container_runtime_preflight import summarize


class TestRuntimePreflight(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for arm, family in (("trixie", "debian"), ("ubuntu", "ubuntu")):
            for scope in ("image", "rootfs"):
                self.report(arm, scope, family, [], 0)

    def report(self, arm, scope, family, findings, status):
        prefix = self.root / f"{arm}-{scope}"
        prefix.with_suffix(".json").write_text(json.dumps({
            "Results": [{"Class": "os-pkgs", "Type": family, "Vulnerabilities": findings}]
        }), encoding="utf-8")
        prefix.with_suffix(".status").write_text(str(status), encoding="utf-8")

    def test_clean_skeleton_is_not_production(self):
        result = summarize(self.root)
        self.assertTrue(result["candidate_preflight_passed"])
        self.assertFalse(result["production_approved"])
        self.assertFalse(result["full_application_built"])

    def test_baseline_failure_kept(self):
        item = {"VulnerabilityID": "SYNTHETIC-CVE", "Severity": "HIGH"}
        self.report("trixie", "image", "debian", [item, item], 1)
        result = summarize(self.root)
        self.assertTrue(result["candidate_preflight_passed"])
        self.assertFalse(result["both_arms_clean"])
        self.assertEqual(result["results"][0]["distinct_ids"], 1)

    def test_wrong_os_rejected(self):
        self.report("ubuntu", "rootfs", "debian", [], 0)
        with self.assertRaisesRegex(ValueError, "Missing expected"):
            summarize(self.root)

    def test_scanner_error_rejected(self):
        self.report("ubuntu", "image", "ubuntu", [], 2)
        with self.assertRaisesRegex(ValueError, "execution error"):
            summarize(self.root)

    def test_failure_without_findings_rejected(self):
        self.report("ubuntu", "rootfs", "ubuntu", [], 1)
        with self.assertRaisesRegex(ValueError, "disagree"):
            summarize(self.root)

    def test_candidate_vulnerability_blocks_preflight(self):
        self.report("ubuntu", "rootfs", "ubuntu",
                    [{"VulnerabilityID": "SYNTHETIC-CVE", "Severity": "CRITICAL"}], 1)
        self.assertFalse(summarize(self.root)["candidate_preflight_passed"])
