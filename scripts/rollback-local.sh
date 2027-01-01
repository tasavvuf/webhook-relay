#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Restore the last good backend after failure, or undo a healthy deployment" "$@"
local_setup
target="$state/previous"
if [[ -f $state/candidate ]]; then
  target="$state/healthy"
fi
[[ -f $target ]] || die "No previous healthy deployment recorded"
sha=$(<"$target")
[[ $sha =~ ^[0-9a-f]{40}$ ]] || die "Invalid rollback state"
docker image inspect "webhook-relay:$sha" >/dev/null 2>&1 || die "Rollback image missing"
activate "$sha"
if [[ -f $state/candidate ]]; then
  mv "$state/candidate" "$state/last-failed"
else
  mv "$state/healthy" "$state/last-reverted"
  mv "$state/previous" "$state/healthy"
fi
