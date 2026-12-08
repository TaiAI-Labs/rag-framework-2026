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
