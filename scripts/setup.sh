#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Prepare local credentials and validate Compose" "$@"
local_setup
echo "Compose ready. Keep $state/local.env with its database volume."
