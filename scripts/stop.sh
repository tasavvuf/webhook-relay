#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Stop local services, retaining database and images" "$@"
local_setup
compose down --timeout 20
