#!/usr/bin/env bash
# CI-only observation wrapper; preserves benchmark command and exit status.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RAG_LOAD_TEST_ISOLATED:-}" == 1 ]]
[[ -z "${QDRANT_API_KEY:-}" && "${QDRANT_TEST_URL:-}" == http://127.0.0.1:6333 ]]
case "${RAG_BENCHMARK_QDRANT_TRANSPORT:-}" in
  default|no_keepalive|retain|connection_close) ;;
  *) exit 2 ;;
esac
[[ "${QDRANT_DIAGNOSTIC_CONTAINER:-}" =~ ^[a-f0-9]{12,64}$ ]]
mkdir qdrant-optimization-report
out=qdrant-optimization-report
# Record only numeric resource fields, never environment or request payloads.
(
  printf 'utc\tcpu\tmemory\tmem_percent\tblock_io\tpids\n'
  for ((i=0; i<120; i++)); do
    printf '%s\t' "$(date -u +%FT%TZ)"
    timeout 4s docker stats --no-stream --format '{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.BlockIO}}\t{{.PIDs}}' "$QDRANT_DIAGNOSTIC_CONTAINER" || printf 'unavailable\n'
    sleep 5
  done
) > "$out/resources.tsv" &
sampler=$!
stop_sampler() {
  kill "$sampler" 2>/dev/null || true
  wait "$sampler" 2>/dev/null || true
}
trap stop_sampler EXIT
printf '%s\n' "$RAG_BENCHMARK_QDRANT_TRANSPORT" > "$out/transport.txt"
started=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)
set +e
RAG_BENCHMARK_QUERY_TRACE=mixed RAG_BENCHMARK_CONNECTION_TRACE=mixed_peer \
  python -m scripts.benchmark_mixed_read_write --documents 100000 --optimization-ab --cycles 5 --workers 8 --readers-per-cycle 80 --out "$out/benchmark.json"
status=$?
set -e
printf '%s\n' "$status" > "$out/exit-status.txt"
stop_sampler
trap - EXIT
# Aggregate only isolated synthetic query access logs; never persist raw logs.
# A diagnostic failure is recorded separately, never masks benchmark exit status.
set +e
timeout 15s docker logs --since "$started" "$QDRANT_DIAGNOSTIC_CONTAINER" 2>&1 | \
  python -m scripts.qdrant_server_query_summary --correlate > "$out/server-query-summary.tmp"
collector_status=$?
if [[ "$collector_status" == 0 ]]; then
  mv "$out/server-query-summary.tmp" "$out/server-query-summary.json"
  collector_status=$?
fi
rm -f "$out/server-query-summary.tmp"
printf '%s\n' "$collector_status" > "$out/server-query-collector-status.txt"
exit "$status"
