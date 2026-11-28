#!/usr/bin/env bash
# Run the four integration phases, including the coordinated Players outage.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
KEEP_RUNNING=0
RUNNER_PID=''
RUNNER_LOG=''

usage() {
    echo "Usage: bash backend/tests/run_integration.sh [--keep-running]" >&2
}

while (($#)); do
    case "$1" in
        --keep-running) KEEP_RUNNING=1 ;;
        -h|--help) usage; exit 0 ;;
        *) usage; echo "Unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

COMPOSE=(docker compose -p monster-tamers-integration
    -f "$ROOT_DIR/backend/docker-compose.yml"
    -f "$ROOT_DIR/backend/compose.integration.yaml")
compose() { "${COMPOSE[@]}" "$@"; }

cleanup() {
    status=$?
    trap - EXIT

    if [[ -n "$RUNNER_PID" ]] && kill -0 "$RUNNER_PID" 2>/dev/null; then
        kill "$RUNNER_PID" 2>/dev/null || true
        wait "$RUNNER_PID" 2>/dev/null || true
    fi
    if [[ -n "$RUNNER_LOG" && -f "$RUNNER_LOG" ]]; then
        rm -f -- "$RUNNER_LOG"
    fi

    if ((status != 0)); then
        compose logs --tail 35 api-gateway us14-encounters players || true
    fi
    if ((status == 0 && KEEP_RUNNING == 1)); then
        echo 'Ambiente mantenuto su https://localhost:5300; i dati contengono già gli incontri della suite.'
    else
        compose down || {
            echo 'Pulizia dell’ambiente di integrazione non riuscita.' >&2
            if ((status == 0)); then status=1; fi
        }
    fi
    exit "$status"
}
trap cleanup EXIT

run_bruno() {
    local phase=$1
    compose --profile tests run -T --no-deps --rm runner run "integration/$phase" --env integration-docker --bail
}

profile_read_count() {
    local logs
    logs="$(compose logs --no-color --no-log-prefix players)"
    awk '/"event":"profile_read","user":"integration-recovery"/ {count++} END {print count+0}' <<<"$logs"
}

compose down
echo 'Costruzione dei servizi reali, preparazione e runner...'
compose --profile tests build
echo 'Avvio dei container backend di integrazione...'
compose up -d --wait --wait-timeout 240

# The fixture password is sent through stdin, not process arguments.
cat "$ROOT_DIR/backend/secrets/test-admin-password" |
    compose exec -T auth python manage.py security-admin --role admin --player-id security-admin
compose --profile tests run -T --no-deps --rm prepare
run_bruno '01-flusso'

# Start the Bruno phase in the background. Stop Players immediately after the
# real profile_read audit event and before XP crediting takes place.
previous_reads="$(profile_read_count)"
RUNNER_LOG="$(mktemp "${TMPDIR:-/tmp}/monster-tamers-integration-runner.XXXXXX")"
docker "${COMPOSE[@]}" --profile tests run -T --no-deps --rm runner run integration/02-guasto --env integration-docker --bail >"$RUNNER_LOG" 2>&1 &
RUNNER_PID=$!
profile_read_observed=0
for ((attempt=0; attempt<350; attempt++)); do
    current_reads="$(profile_read_count)"
    if ((current_reads > previous_reads)); then
        profile_read_observed=1
        break
    fi
    if ! kill -0 "$RUNNER_PID" 2>/dev/null; then
        break
    fi
    sleep 0.1
done

if ((profile_read_observed == 0)); then
    cat "$RUNNER_LOG"
    if wait "$RUNNER_PID"; then RUNNER_PID=''; else runner_status=$?; RUNNER_PID=''; exit "$runner_status"; fi
    echo 'La lettura del profilo non è stata osservata: il guasto non è stato applicato.' >&2
    exit 1
fi

echo 'Profilo letto: arresto reale di Giocatori prima dell’accredito XP...'
compose stop -t 1 players
if wait "$RUNNER_PID"; then
    RUNNER_PID=''
    cat "$RUNNER_LOG"
else
    runner_status=$?
    RUNNER_PID=''
    cat "$RUNNER_LOG"
    exit "$runner_status"
fi

# Restart Players without recreating its temporary database; recovery needs
# the same pending encounter and the already applied collection effect.
compose up -d --no-deps --no-recreate --wait --wait-timeout 180 players
run_bruno '03-recupero'

# Restart application processes while keeping MySQL alive to prove persistence.
compose restart players us06-collection us14-encounters
compose up -d --no-recreate --wait --wait-timeout 180
run_bruno '04-persistenza'

echo 'Tutte le fasi di integrazione sono superate.'
