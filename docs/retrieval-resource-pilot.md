# Retrieval client resource pilot — Issue #25

The existing synthetic 100k workload, four query routes, 80 queries per level,
four worker levels and guarded quality floor are unchanged. A separate
diagnostic runs five guarded configurations in sequential fresh client
processes against the same isolated Qdrant service on one GitHub-hosted runner:
baseline, compact BM25 only, adaptive hybrid only, document cache only, all
three combined. Each process creates/deletes its own collection; fixed order,
one observation per configuration. Default REST transport only, no retries.

Nine Linux client RSS snapshots are taken outside timed queries: start,
corpus ready, after ingestion, after lexical build, after warmup, after each
worker level. VmRSS is instantaneous and approximate; ru_maxrss is a
cumulative process high-water mark, not a phase-local peak. Neither measures
server RAM. Compare configuration deltas with quality, throughput, latency,
and cache statistics; no independent causal or production claim from one
fixed-order run. No runtime change, new quality threshold, or acceptance
substitution. The original four-mode benchmark continues separately.

Before scaling, require all five arms and phase snapshots, exact identity,
consistent recall counts, existing guarded floors/tolerance and zero invalid
results. Preserve failures and incomplete measurements. This first pilot
is intentionally restricted to 100k and one runner; only expand to other
scales or repeat/counterbalance if the observed evidence warrants it.
