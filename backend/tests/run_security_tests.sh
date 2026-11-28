#!/usr/bin/env bash
# Run Bruno security API checks against an isolated Docker Compose stack.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
KEEP_RUNNING=0

usage() {
    echo "Usage: bash backend/tests/run_security_tests.sh [--keep-running]" >&2
}

while (($#)); do
    case "$1" in
        --keep-running) KEEP_RUNNING=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage; echo "Unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

COMPOSE=(docker compose -p monster-tamers-access-tests
    -f "$ROOT_DIR/backend/docker-compose.yml"
    -f "$ROOT_DIR/backend/compose.security.yaml")
compose() { "${COMPOSE[@]}" "$@"; }

cleanup() {
    status=$?
    trap - EXIT
    if ((status != 0)); then
        compose logs --tail 20 auth api-gateway || true
    fi
    if ((status == 0 && KEEP_RUNNING == 1)); then
        echo 'Ambiente di sicurezza mantenuto; per rimuoverlo eseguire docker compose down --volumes --remove-orphans.'
    else
        compose down --volumes --remove-orphans || {
            echo 'Pulizia dell’ambiente di sicurezza non riuscita.' >&2
            if ((status == 0)); then status=1; fi
        }
    fi
    exit "$status"
}
trap cleanup EXIT

compose down --volumes --remove-orphans
compose --profile tests build
compose up -d --wait --wait-timeout 240

# Send the fixture password on stdin so it does not appear in process arguments.
cat "$ROOT_DIR/backend/secrets/test-admin-password" |
    compose exec -T auth python manage.py security-admin --role admin --player-id security-admin

compose --profile tests run -T --rm --no-deps runner
echo 'Tutte le prove Bruno di sicurezza sono passate.'
