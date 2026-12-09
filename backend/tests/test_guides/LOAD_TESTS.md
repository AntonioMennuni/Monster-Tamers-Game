# Locust load tests

This guide explains how to start, monitor, and stop the load test. Run the
commands from the `lab_project` root directory. PowerShell procedures for
Windows and Bash procedures for Linux are provided.


## Purpose and scope

Locust simulates players using the public REST APIs through the API Gateway. It
does not send requests directly to microservices or databases during the test.
The frontend is not started.

Each simulated player uses a distinct player ID and repeats the same cycle: read
the collection, catalog, and team; start an encounter; request resolution if the
encounter is still pending; then read history and the profile. Each completed
cycle uses a new `request_id` to create a distinct encounter instead of repeating
an already completed idempotent request. If the response is uncertain, Locust
retains the same `request_id` or `encounter_id` and does not start another
encounter until the current one is complete. Locust waits 1–3 seconds between
cycles.

The custom `FiveTenThirtyShape` configuration automatically runs three
consecutive stages:

| Time since start | Concurrent users | Spawn rate |
|---|---:|---:|
| 0–60 secondi | 5 | 1 utente/secondo |
| 60–120 secondi | 10 | 1 utente/secondo |
| 120–180 secondi | 30 | 2 utenti/secondo |

Users remain active as the test moves between stages, so the profile uses 30
distinct players in total. Locust stops the test after 180 seconds.


## Authentication and fixtures

Each user logs in with their own account and accesses only their own progress.
Before the JWT expires, the user performs a new password grant. A pending
encounter is resumed with the same ID, preserving the key for an uncertain
response. Passwords are derived with HMAC from the `load-password-key`, mounted
only in the preparer and Locust. The JSON file contains usernames and player IDs,
not passwords or tokens. The login limit is 120 requests per minute in this
environment only. When using Drive, run the test from the local copy described
in the main README.


## Files involved

- `locustfile.py` defines the application cycle and the 5-, 10-, and 30-user stages.
- `prepare_players.py` creates 30 disposable players through the services: it registers each account, logs in with OAuth2 through the Gateway, and saves a team using that player's JWT. It does not execute SQL.
- `Dockerfile` builds the temporary preparation container.
- `Dockerfile.locust` builds the Locust container and includes the scenario in the image.
- `backend/compose.load.yaml` adds the preparation and Locust services and uses temporary databases separate from the project databases.
- Docker volumes `load-fixtures` and `load-results` share the test IDs and reports, respectively.


## Requirements

- Docker Desktop running with the Linux engine.
- Docker Compose 2.24.4 o successivo, necessario per `!reset` e `!override`.
- Internet access on the first run to download the Locust image and build the project images.


## Full test run

The commands use a separate Compose project named `monster-tamers-load`.

Run the commands from the `lab_project` root directory.
Docker Desktop must be running.

On Windows

```powershell
.\scripts\make-secrets.ps1
```

Locust and the preparer verify TLS using the bundle mounted by Compose. No
certificate verification is skipped or disabled.

1. Remove any previous run of the load-test environment and its temporary volumes:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
   ```

   This removes disposable databases and reports/fixtures associated with
   `monster-tamers-load`. It does not remove containers, persistent volumes, or
   data belonging to the regular `monster-tamers-project`.

2. Build and start the isolated stack:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
   ```

   Compose starts the five temporary MySQL databases, the microservices, the
   Gateway, and `prepare-load`. The preparer creates the 30 profiles, their
   collections, and their teams, then writes the IDs to `/fixtures/players.json`.
   Locust starts only if `prepare-load` exits with code 0, and reads that file
   from the shared volume.

3. Check the status and confirm preparation completed:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
   ```

   The preparer log must show `Prepared 30 players` and the container must be
   `Exited (0)`. The Locust container must be `Up`; `api-gateway` and the
   application services must be healthy.

On Linux

Generate the secrets on the first run, then remove any previous load-test run
and its temporary volumes:

```bash
bash scripts/make-secrets.sh
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Build and start the isolated stack:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
```

Compose starts the five temporary MySQL databases, the microservices, the Gateway,
and `prepare-load`. The preparer creates 30 profiles, collections, and teams;
Locust starts only if preparation exits with code 0. Check the status and logs:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
```

The preparer log must show `Prepared 30 players` and the container must be
`Exited (0)`. Locust must be `Up`; the Gateway and application services must be
healthy. Then open `http://localhost:8089` and click **Start**.


## Starting the test from the Locust page

Open [http://localhost:8089](http://localhost:8089). The port is published only on `127.0.0.1`.

Click **Start** to begin the profile. The fields for manually entering the user
count and spawn rate are disabled because `FiveTenThirtyShape` sets them
automatically. You do not need to start three separate tests: one run progresses
from 5 to 10 and then 30 users.

You can also inspect the test API Gateway at
[https://localhost:5301](https://localhost:5301). Locust reaches it on the Docker
network at `https://api-gateway:8000`.


## Reading the results

- **Users:** simulated users active at that moment. The graph should show the 5-, 10-, and 30-user stages.
- **RPS (requests per second):** total HTTP requests sent per second by all users. Each cycle contains multiple requests, so RPS is usually higher than the user count.
- **Requests:** request count per endpoint and overall. Use it to compare traffic volume across stages.
- **Failures:** requests with an unexpected status, non-JSON response, connection error, or incomplete/inconsistent game result. A `202 pending` is an expected HTTP response, but Locust records the cycle as incomplete (an application-level failure), keeps the ID, and retries the same encounter. Therefore, a nonzero count can indicate either an error or encounters that are still pending; check the Failures table and service logs.
- **Response time:** how long requests take. The median is the central request time; percentiles such as p95 and p99 show the response time within which 95% and 99% of requests, respectively, completed. A few very slow requests can skew the average.

To compare stages, consider the user count, RPS, failures, and response-time
percentiles together, and wait for each stage's load to stabilize. Higher RPS
means more requests are being processed, but does not by itself show that the
service is responding quickly or without errors. Results depend on the machine
running Docker and are not a universal measure of system capacity.


## Saving the reports

When the run is complete, copy the reports from the Docker volume before removing
the stack:

```powershell
New-Item -ItemType Directory -Force backend/tests/load/results | Out-Null
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```

The `backend/tests/load/results/` folder contains `report.html` and the
`locust_*.csv` files. Open `report.html` in a browser to view the summary, charts,
and request details. These are generated files, and the folder is excluded from
the repository.

On Linux, from the `lab_project` root directory:

```bash
mkdir -p backend/tests/load/results
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```


## Stopping and rerunning the test

After saving the reports, stop and remove the stack and its temporary data:

```powershell
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

On Linux, use the same command:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

To rerun the test from scratch, repeat the startup commands for your operating
system. Resetting is necessary because preparation recreates the same test IDs
and requires clean databases.


## Quick troubleshooting

- If Locust does not start, check `prepare-load` first: a nonzero exit code prevents the Locust service from starting.
- If preparation does not create the players, check connectivity to the Gateway and services, then inspect the logs with `docker compose ... logs --no-color prepare-load`.
- If Locust cannot find `players.json`, confirm preparation completed successfully and that both services share the `load-fixtures` volume.
- If the interface still shows zero users, click **Start**. The Locust container can be running while the scenario remains idle until started through the interface.
- If a port is already in use, stop the other container publishing it or free port `8089` or `5301`, then recreate the load-test stack.
