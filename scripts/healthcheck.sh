#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
base_url "Check liveness and readiness" "$@"
for path in live ready; do
  probe "$url/health/$path" | jq -e '.status == "ok"' >/dev/null || die "Health check failed: $path"
done
echo "Liveness and readiness passed"
