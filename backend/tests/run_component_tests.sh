#!/usr/bin/env bash
# Run each real component suite in its isolated Compose environment.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPONENTS=(catalog players collection encounters)

for component in "${COMPONENTS[@]}"; do
    compose=(docker compose -f "$ROOT_DIR/backend/compose.${component}.yaml")
    echo "=== Component: $component ==="

    "${compose[@]}" down

    if ! "${compose[@]}" --profile tests build; then
        "${compose[@]}" down || true
        exit 1
    fi
    if ! "${compose[@]}" up -d --wait --wait-timeout 240; then
        "${compose[@]}" down || true
        exit 1
    fi
    if ! "${compose[@]}" --profile tests run -T --rm --no-deps runner; then
        "${compose[@]}" down || true
        exit 1
    fi

    "${compose[@]}" down
done

echo 'Tutti i componenti sono passati.'
