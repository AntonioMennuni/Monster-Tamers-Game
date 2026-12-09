#!/usr/bin/env sh
# Use the same generator on Linux and in CI; this script does not rotate data-encryption keys.
set -eu
ROOT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT_DIR"
if command -v python3 >/dev/null 2>&1 && python3 -c 'import cryptography' 2>/dev/null; then
    exec python3 scripts/generate_secrets.py "$@"
fi
docker build -t monster-tamers-secrets -f scripts/Dockerfile.secrets .
mkdir -p backend/secrets
container_id="$(docker create monster-tamers-secrets "$@")"
trap 'docker rm "$container_id" >/dev/null' EXIT
docker cp backend/secrets/. "$container_id:/seed/"
docker start -a "$container_id"
docker cp "$container_id:/generated/." backend/secrets/
