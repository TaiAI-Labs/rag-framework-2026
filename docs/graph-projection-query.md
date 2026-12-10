# Structural projection query

This is the next M06 infrastructure subdivision, not reviewed knowledge graph retrieval. query_projection requires an existing GraphProjectionStorage, slot, independently reconstructed expected projection and exact phrase. It does not authenticate sources or infer edges. It validates the full snapshot and normalized rows inside the same SQLite read transaction as the indexed traversal.

The traversal uses undirected hops, depth 0–3, sorted IDs in each breadth-first layer, limit 1–128. Optional exact work/edition filters apply to seeds and all intermediary nodes. Reachable count includes all reachable eligible nodes within depth before limiting; omitted count is the difference. Return induced edges in original edge order, including self-loops or parallel edges if present. Literal phrase matching does not interpret wildcard syntax.

The full snapshot validation remains O(projection size) and materializes normalized rows. No latency or memory improvement is asserted. The synthetic benchmark measures SQLite including full validation and a reference excluding validation; the timings are not an equal-cost speedup comparison. All original reviewed graph quality, disk query, scale and recovery gates remain separate. Trusted private local database only; no runtime API wiring, production migration or promotion.
