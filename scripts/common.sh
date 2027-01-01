#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

die() { echo "$*" >&2; exit 1; }
need() {
  for tool in "$@"; do
    command -v "$tool" >/dev/null || die "Missing $tool"
  done
}

usage() {
  local description=$1
  shift
  case ${1:-} in
    -h|--help) echo "Usage: $0 $description"; exit 0 ;;
    "") ;;
    *) echo "Usage: $0 $description" >&2; exit 2 ;;
  esac
}

compose() {
  timeout 600 docker compose -f compose.yaml -p "$project" --env-file "$state/local.env" "$@"
}

local_setup() {
  need docker timeout flock openssl curl jq
  timeout 10 docker info >/dev/null 2>&1 || die "Start Docker first"
  timeout 10 docker compose version >/dev/null || die "Install Compose v2"
  project=${RELAY_PROJECT:-webhook-relay}
  [[ $project =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "Invalid RELAY_PROJECT"
  export RELAY_PORT=${RELAY_PORT:-8000} RELAY_UI_PORT=${RELAY_UI_PORT:-5173}
  for port in "$RELAY_PORT" "$RELAY_UI_PORT"; do
    [[ $port =~ ^[1-9][0-9]{0,4}$ ]] || die "Invalid port"
    (( port <= 65535 )) || die "Invalid port"
  done
  [[ $RELAY_PORT != "$RELAY_UI_PORT" ]] || die "Use distinct API and UI ports"
  unset RELAY_DB_PASSWORD RELAY_IMAGE
  state=".relay/$project"
  umask 077
  mkdir -p "$state"
  exec 9>"$state/lock"
  flock -n 9 || die "Another operation is running"
  if [[ ! -f "$state/local.env" ]]; then
    password=$(openssl rand -hex 24)
    printf 'RELAY_DB_PASSWORD=%s\n' "$password" > "$state/local.env"
  fi
  [[ $(<"$state/local.env") =~ ^RELAY_DB_PASSWORD=[a-f0-9]{48}$ ]] || die "Invalid local.env"
  compose config --quiet
}

base_url() {
  local description="[BASE_URL]  $1"
  shift
  case ${1:-} in -h|--help) usage "$description" "$1" ;; esac
  usage "$description" "${2:-}"
  need curl jq
  url=${1:-http://127.0.0.1:${RELAY_PORT:-8000}}
  [[ $url =~ ^https?://[a-zA-Z0-9.-]+(:[0-9]{1,5})?$ ]] || die "Expected an HTTP(S) origin without credentials or path"
  if [[ -n ${BASH_REMATCH[1]} ]]; then
    port=${BASH_REMATCH[1]:1}
    (( 10#$port >= 1 && 10#$port <= 65535 )) || die "Invalid port"
  fi
}

probe() {
  curl -q -fsS --connect-timeout 3 --max-time 6 "$@"
}

activate() {
  export RELAY_IMAGE="webhook-relay:$1"
  local revision
  revision=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$RELAY_IMAGE")
  [[ $revision == "$1" ]] || die "Image revision mismatch"
  compose up -d --no-build --pull never --wait --wait-timeout 75 backend
  scripts/smoke-test.sh
  echo "Healthy backend $1"
}
