# Cross-book entity resolution — reviewed literal candidate pilot

The engine rebuilds the existing reviewed entity/attribute bindings before
proposing pairs. Same normalized literal within the same reviewed topic, from
different works, is only a candidate signal; two books may use the same word
for different entities. The method does not discover aliases or resolve
pronouns, does not remove Vietnamese accents, and makes no inference from
attributes. Each candidate retains work, edition, chapter, source digest,
exact entity span, reviewed claim and source evidence.

Call prepare_entity_resolution with the same six inputs as
assemble_entity_bindings. Reviewers independently assign every pair ID
same_entity, different_entity or uncertain in two declarations containing
reviewer_id, bundle_digest and labels. Call resolve_reviewed_entity_pairs
with the original six inputs plus both declarations. The digest binds the
upstream review, exact evidence, candidate list and pair budget. Only agreeing
non-uncertain labels are retained; conflicts are unresolved. There is no
transitive closure or merge even if two pairs share an endpoint.

The maximum included pair count is 256; all candidate pairs are counted,
and budget omissions reported. The input binding limit is already 256.
Keep private sources and declarations local. Synthetic CI proves the protocol,
not identity correctness, source rights or independent human adjudication.
No graph schema, retrieval behavior or default selector changes.
