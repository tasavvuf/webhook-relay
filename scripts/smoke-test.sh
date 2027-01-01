#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
base_url "Check health and the built-in sink" "$@"
scripts/healthcheck.sh "$url"
probe -H 'Content-Type: application/json' -d '{}' "$url/api/demo/sink" |
  jq -e '.ok == true and .demo_sink == true and .bytes_received == 2' >/dev/null || die "Demo sink failed"
echo "Smoke test passed"
