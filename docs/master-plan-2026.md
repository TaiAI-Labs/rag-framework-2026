# Master Plan — 2026-12-07

Goal: source-grounded Vietnamese/multilingual retrieval, deep reading, book review and cross-book synthesis, with durable data, bounded execution and explicit acceptance.

| Phase | Work | Status |
|---|---|---|
| Core | Recovery, transactional index, retrieval 2.0, real concurrent retrieval, mixed read/write, Knowledge Library 2.0 | Existing benchmark passes |
| Core | Qdrant transport | 4/4 latest; monitor after two failures |
| Core | Benchmark cache / selective executor | Continued acceptance |
| Book | Hierarchical semantic, compression, verification, fidelity, quarantine, real-book suite | Existing CI evidence; real-book semantic acceptance incomplete |
| Book | Multi-level summary, deep reading, critical review, multi-book, argument map, cross-book relations | Integrated tests pass |
| Book | Semantic matching | 15/15 synthetic tests pass |
| Book | Entity attribute binding | 16/16 synthetic tests pass |
| Book | Real-model semantic matching | BGE-M3 pilot added; pending CI |
| Book | Reviewed knowledge graph | Concurrent commit 7d275cb; CI pending |
| Reasoning | Automatic entity extraction, relation inference, cross-book synthesis, deep review generation | Not implemented |
| Reasoning | Multilingual NLI, router, local generation | Failed gates |
| Production | Container security, historical secret review | Failed gates |
| Production | Acceptance | Blocked; PR draft, no merge |

Next: review real-model pilot precision/recall and errors before expanding inference; retain strict security gates, investigate recurrent Qdrant instability and resolve NLI/router/local generation blockers. Real authorized books and genuinely independent review remain required. No blanket exemptions, no history rewrite or production approval.
