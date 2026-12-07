# Automatic entity extraction — conservative proposal pilot

597605c: 19 completed, 14 successful, 5 failed. Standard Python 3.12 1137 passed, 1 skipped, 16 subtests; long-form 302 passed (11 knowledge graph tests added); real BGE-M3 pilot precision 100%, recall 11/12 (91.67%), fixed threshold .65. Qdrant 4/4 twice consecutively. Existing NLI/router/local generation/security/container gates remain failed.

New opt-in Vietnamese modal-clause proposal API uses literal spans and abstains on compound or unsupported clauses. No model, coreference, scope extraction, automatic acceptance or cross-book identity resolution. Negation is retained in attribute text. Existing review bundle is reconstructed, independent binding review remains mandatory. A matched pattern is not proof of valid grammar or semantics. Scope absence must not be treated as unrestricted applicability. 14 synthetic cases, no separate workflow. Real-world coverage and precision not measured. No merge or default changes.
