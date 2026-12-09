# Historical secret owner review

Current tree clean does not establish that historical credentials are revoked.
Run the original Gitleaks gates unchanged. The locator-only workflow exports
rule, path, line, commit and derived ID, not secret/match values, author data,
or raw scanner reports. Its final step intentionally fails if either scanner
returns nonzero. A passing inventory generator is not a passing security gate.

Use the private artifact from Historical secret locator review. Inspect each
historical location privately in an authorized environment; do not paste
credentials into issues, chat, logs, or review JSON. For an actual or suspected
credential, revoke/rotate at the provider, review access logs, and retain
evidence privately. For a demonstrably noncredential (e.g. public checksum or
test fixture), record the rationale separately in a private owner record.
Mark the corresponding template status as suspected_credential,
revocation_declared, or noncredential_declared. Leave unresolved as unreviewed.
Do not upload the completed owner record to a public repository.

The CLI can validate the coverage of the review against the same two local
scanner reports with --review; stale inventory digests and missing IDs fail.
Declarations do not prove revocation, noncredential status, or reviewer identity.
No allowlist, history rewrite, or scanner bypass is authorized by this protocol.
Any eventual history remediation needs separate owner coordination and
fresh independent scans.

Latest observed PR b8799d7 (run 47979435159): seven historical findings,
zero current-tree findings. Six generic-api-key and one curl-auth-header.
Locations include NLI pilot, intelligent-router workflow (three historical
locations), security smoke script, README and deployment docs. These are
unclassified detections, not seven confirmed exposed secrets.

## Owner disposition (2026-12-09)

The repository owner reviewed all seven historical locators and classified each
as a non-credential. They are excluded by exact `commit:path:rule:line`
fingerprint in `.gitleaksignore`. No rule, path or current-tree scan is waived;
any new finding still fails the gate.

| Locator | Classification |
|---|---|
| `scripts/benchmark_nli_pilot.py:18` | Public SHA-256 checksum of a pinned model file |
| `.github/workflows/intelligent-router.yml:264/276` (3 commits) | `actions/cache` key names |
| `scripts/security_smoke.sh:12` | Provider key variables set to empty strings |
| `docs/deployment.md:120` | curl example placeholder `replace_with_a_long_random_key` |
| `README.md:102` | Example config placeholder with `ENABLE_API_AUTH=false` |

Operational follow-up (outside CI): confirm no deployment uses either
documentation placeholder as a real `API_KEYS` value.

## Additional documentation detections — 2026-12-09

The second M01 security run identified two historical locations and the same two current locations in duplicated acceptance prose. The exact source lines were inspected against the reported commits; they contain workflow identifiers, test metrics and status text, not credentials. Reflowed the current prose and recorded two exact historical exclusions only. The earlier seven owner-reviewed entries are unchanged. No current-tree exception or broader rule waiver is introduced. Fresh scanning is required; neither this review nor the inventory establishes production approval.
