#!/usr/bin/env sh
# Use the same generator on Linux and in CI; existing data-encryption keys are preserved.
set -eu
ROOT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
# Resolve all paths from the project root, regardless of the caller's current directory.
cd "$ROOT_DIR"
# Prefer host Python when cryptography is installed; otherwise use the helper image.
if command -v python3 >/dev/null 2>&1 && python3 -c 'import cryptography' 2>/dev/null; then
    exec python3 scripts/generate_secrets.py "$@"
fi
docker build -t monster-tamers-secrets -f scripts/Dockerfile.secrets .
# Create the destination directory and a temporary helper container for secret generation.
mkdir -p backend/secrets
container_id="$(docker create monster-tamers-secrets "$@")"
trap 'docker rm "$container_id" >/dev/null' EXIT
docker cp backend/secrets/. "$container_id:/seed/"
docker start -a "$container_id"
docker cp "$container_id:/generated/." backend/secrets/
