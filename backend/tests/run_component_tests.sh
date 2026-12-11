#!/usr/bin/env bash
# Run each real component suite in its isolated Compose environment.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPONENTS=(catalog players collection encounters)
if (( $# > 0 )); then
    case "$1" in
        catalog|players|collection|encounters) ;;
        *) echo "Unknown component: $1" >&2; exit 2 ;;
    esac
    if (( $# != 1 )); then
        echo "Usage: $0 [catalog|players|collection|encounters]" >&2
        exit 2
    fi
    COMPONENTS=("$1")
fi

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

echo "Component suites passed: ${COMPONENTS[*]}"
