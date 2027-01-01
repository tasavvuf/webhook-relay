#!/usr/bin/env bash
# shellcheck source=scripts/common.sh
source "$(dirname "$0")/common.sh"
usage "  Exercise a broken commit in an isolated local clone on port 18081" "$@"
need git mktemp sed curl docker timeout
mkdir -p .relay
demo=$(mktemp -d .relay/drill-XXXXXXXX)
timeout 60 git clone -q --local --no-hardlinks . "$demo"
cd "$demo"
export RELAY_PROJECT="relay-drill-$$-$RANDOM" RELAY_PORT=18081 RELAY_UI_PORT=15173
echo "Isolated project $RELAY_PROJECT in $demo"
trap 'scripts/stop.sh' EXIT
good=$(git rev-parse HEAD)
scripts/deploy-local.sh

# Introduce a database query error only in the temporary clone.
sed -i 's/SELECT 1/SELECT 1 \/ 0/' backend/app/main.py
git -c user.name=Drill -c user.email=drill@example.invalid commit -qm "Break readiness" -- backend/app/main.py
bad=$(git rev-parse HEAD)
if scripts/deploy-local.sh; then
  die "Broken deployment unexpectedly succeeded"
fi
state=".relay/$RELAY_PROJECT"
[[ $(<"$state/candidate") == "$bad" && $(<"$state/healthy") == "$good" ]] || die "Unexpected deployment state"
code=$(curl -q -sS --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$RELAY_PORT/health/ready")
[[ $code == 503 ]] || die "Expected readiness HTTP 503"
echo "Confirmed failed revision $bad (503). Rolling back."
scripts/rollback-local.sh
container=$(docker compose -p "$RELAY_PROJECT" --env-file "$state/local.env" ps -q backend)
[[ $(docker inspect -f '{{.Image}}' "$container") == "$(docker image inspect -f '{{.Id}}' "webhook-relay:$good")" ]] ||
  die "Recovered image mismatch"
echo "Verified recovery of $good"
