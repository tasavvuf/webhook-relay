#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Deploy the committed HEAD backend and record it after health checks" "$@"
local_setup
need git
sha=$(git rev-parse --verify HEAD)
image="webhook-relay:$sha"
if ! docker image inspect "$image" >/dev/null 2>&1; then
  git -c tar.umask=0077 archive "$sha:backend" | timeout 600 docker build --label "org.opencontainers.image.revision=$sha" -t "$image" -
fi
compose up -d --wait --wait-timeout 60 db
echo "$sha" > "$state/candidate"
activate "$sha"
if [[ -f $state/healthy && $(<"$state/healthy") != "$sha" ]]; then
  cp "$state/healthy" "$state/previous"
fi
echo "$sha" > "$state/healthy.tmp"
mv "$state/healthy.tmp" "$state/healthy"
mv "$state/candidate" "$state/last-deployed"
