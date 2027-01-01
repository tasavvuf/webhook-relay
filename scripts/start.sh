#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Build and start Postgres, API and UI" "$@"
local_setup
compose up -d --build --wait --wait-timeout 120
scripts/smoke-test.sh
probe "http://127.0.0.1:$RELAY_UI_PORT/" | grep 'id="root"' >/dev/null
echo "UI at http://localhost:$RELAY_UI_PORT"
