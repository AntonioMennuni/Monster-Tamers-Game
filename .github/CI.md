# Continuous integration in Monster Tamers

Continuous integration (CI) is the practice of integrating small changes frequently and checking them automatically. In Monster Tamers, the CI workflow gives reviewers feedback on a proposed change and checks the integrated code again after a merge into `main`. The pipeline is specified in the file [ci.yml](workflows/ci.yml)

For example, changing a monster ID can affect catalog lookups, image URLs and API tests. A developer can use the separate results for the Catalog unit tests, component tests and integration tests to see which parts of the system need attention.

## When the workflow runs

| GitHub event | Trigger | Purpose |
|---|---|---|
| `push` | A push to any branch or tag | Check the pushed revision, including feature branches and merges into `main`. |
| `pull_request` | A pull request opens, reopens or receives new commits | Check how the proposed changes integrate with the target branch. |
| `schedule` | Every Monday at 04:17 UTC (`17 4 * * 1`) | Recheck the default branch even when nobody has pushed. New vulnerability reports can affect existing dependencies and images. |
| `workflow_dispatch` | A maintainer selects **Actions → CI and security → Run workflow** | Run the checks manually for a selected revision. |

A push to a branch with an open pull request can trigger two runs. The event shown in GitHub Actions distinguishes the branch check from the pull request check.

## Parallel execution and failure isolation

The workflow currently expands to **28 jobs**. Each job runs on its own `ubuntu-latest` runner in parallel with all the other jobs. Independent jobs can run in parallel as runner capacity permits. GitHub queues jobs when all available runners are busy.

The only explicit dependency is `unit-tests` → `discover-unit-tests`. Discovery publishes a JSON list of test files. GitHub reads that list with `fromJSON` and creates one job per file. Adding a matching file automatically adds a job. If discovery fails, GitHub skips the dependent unit tests while the other suites can continue.

All four matrices use `fail-fast: false`. For example, a failing Collection component test leaves the Catalog, Players and Encounters jobs free to finish. Each reports its own result, and a failed job still causes the workflow to fail.

Steps within a job run in order. A failure normally skips subsequent steps in that job. The integration phases share state and must run in sequence so that recovery can resume the encounter interrupted during the failure phase.

## Jobs and tools

The table uses the job names shown in GitHub Actions. The 28 jobs include discovery, 13 unit test files, four component suites, two system-level suites, four source analyses and four image scans.

| Job | What it checks or produces | Main tools |
|---|---|---|
| `discover-unit-tests` | Finds `test_*.py` and `*_test.py` recursively under `backend/tests/unit/`, sorts the paths and fails if the list is empty. | Python, pathlib, JSON, GitHub Actions outputs |
| `unit-tests (test_catalog.py)` | Catalog parsing, monster IDs, rarity distribution, portraits and missing resources. | Python 3.12, pytest |
| `unit-tests (test_collection_rules.py)` | Collection rules and selection of the initial common monsters. | Python 3.12, pytest |
| `unit-tests (test_effect_receipts.py)` | Duplicate effect handling, upgrade receipts and batch rollback. | Python 3.12, pytest |
| `unit-tests (test_encounter_recovery.py)` | Pending encounters, retries and completion after a failure. | Python 3.12, pytest |
| `unit-tests (test_game_rules.py)` | Team rules, matchmaking, scores and encounter outcomes. | Python 3.12, pytest |
| `unit-tests (test_gateway.py)` | Gateway routing, request forwarding and upstream responses. | Python 3.12, pytest |
| `unit-tests (test_http_helpers.py)` | HTTP helper behavior, including timeouts and connection failures. | Python 3.12, pytest |
| `unit-tests (test_password_policy.py)` | Password policy and consistent enforcement across account operations. | Python 3.12, pytest |
| `unit-tests (test_players_rules.py)` | XP calculation, reward thresholds and repeated encounter credits. | Python 3.12, pytest |
| `unit-tests (test_security.py)` | JWT validation, permissions, resource ownership and protection of stored data. | Python 3.12, pytest, PyJWT, cryptography |
| `unit-tests (test_service_actions.py)` | Service actions and readiness checks. | Python 3.12, pytest |
| `unit-tests (test_tls_configuration.py)` | Database certificate and server identity verification settings. | Python 3.12, pytest |
| `unit-tests (test_transactions.py)` | Transaction handling and per-player locking. | Python 3.12, pytest |
| `component-tests (catalog)` | Catalog API responses, monster details and images. | Bash, Docker Compose, MySQL, Bruno CLI |
| `component-tests (players)` | Player profiles, XP credits and reward thresholds. | Bash, Docker Compose, MySQL, Bruno CLI |
| `component-tests (collection)` | Collection initialization, ownership, rewards and upgrades. | Bash, Docker Compose, MySQL, Bruno CLI |
| `component-tests (encounters)` | Teams, encounters, history and recovery from dependency failures. | Bash, Docker Compose, MySQL, Bruno CLI |
| `integration-tests` | Runs the normal flow, injected failure, recovery and persistence phases against real services. Then checks database storage before cleanup. | Docker Compose, Bruno CLI, Bash, Python, `verify-storage.py` |
| `api-security-tests` | Exercises authentication and authorization through the Gateway, checks audit logs and verifies protected requests with Auth stopped. | Docker Compose, Bruno CLI, Bash, Python, Requests |
| `python-static-analysis` | Detects risky Python patterns of medium severity or higher in the backend and scripts. | Bandit |
| `python-dependency-analysis` | Audits direct and transitive Python dependencies of services and test tools. | pip-audit |
| `javascript-analysis` | Checks frontend and Bruno runner JavaScript and audits their npm dependencies. | Docker, ESLint, npm audit |
| `trivy-source-analysis` | Checks for tracked secret files, exposed secrets and HIGH or CRITICAL configuration findings. | Git, Docker, Trivy |
| `docker-images (backend)` | Builds and scans application images discovered in the main Compose file. Also handles the registry inventory described below. | Docker Compose, Trivy |
| `docker-images (frontend)` | Builds and scans the web frontend and JavaScript analysis images. | Docker, Trivy |
| `docker-images (database)` | Builds and scans images for `mysql-*` services, checking the shared MySQL image once. | Docker Compose, Trivy |
| `docker-images (test-tools)` | Builds and scans Bruno, Locust, the load and integration preparers, the dependency stub and the secrets helper. | Docker, Trivy |

The component jobs generate temporary credentials and run separate Compose projects. Bruno executes requests in order within each suite. The [Locust load tests](../backend/tests/test_guides/LOAD_TESTS.md) run separately from CI.

The four source analysis jobs (`python-static-analysis`, `python-dependency-analysis`, `javascript-analysis` and `trivy-source-analysis`) and the four Docker image scanning jobs (`docker-images (backend)`, `docker-images (frontend)`, `docker-images (database)` and `docker-images (test-tools)`) call [security-checks.py](../scripts/security-checks.py) with the options listed in the table below.

Each image undergoes a secret scan and a vulnerability scan. Embedded secrets and HIGH or CRITICAL vulnerabilities fail the check. On scheduled and manual runs, `docker-images (backend)` also scans the immutable image digests listed in the repository variable `DEPLOYED_IMAGES`. An empty inventory produces a notice. On pushes and pull requests, GitHub marks that additional step as skipped.

## Reading the results

Open **Actions → CI and security**, select the run for the commit and event you want to inspect, then open a job and expand the failed step. The pytest and Bruno logs identify the individual test or request. The **Artifacts** section of the run summary contains downloadable analysis reports.

| Analysis job | Artifact | Option for local reproduction using security-checks.py |
|---|---|---|
| `python-static-analysis` | `python-static-reports` | `--python-static` |
| `python-dependency-analysis` | `python-dependency-reports` | `--python-dependencies` |
| `javascript-analysis` | `javascript-analysis-reports` | `--javascript` |
| `trivy-source-analysis` | `trivy-source-reports` | `--trivy-source` |
| `docker-images (backend)` | `security-image-reports-backend` | `--images-backend` |
| `docker-images (frontend)` | `security-image-reports-frontend` | `--images-frontend` |
| `docker-images (database)` | `security-image-reports-database` | `--images-database` |
| `docker-images (test-tools)` | `security-image-reports-test-tools` | `--images-test-tools` |

Each analysis job uses `if: always()` to attempt to upload available reports after a failure. A failure before report generation can leave only the job log. To reproduce a check locally, follow the [security analysis setup](../backend/tests/test_guides/SECURITY_ANALYSIS.md) and pass the corresponding option to the script. For example, run `python scripts/security-checks.py --images-frontend` from the project root.

## Dependabot

[Dependabot](dependabot.yml) checks the configured dependency sources **weekly**. Its update schedule is separate from the Monday CI run.

| Ecosystem | What Dependabot checks |
|---|---|
| pip | Python requirements in the backend services, test tools and load tests. |
| Docker | Base images in the configured service, database, frontend, test and helper Dockerfiles. |
| npm | Packages in the frontend and Bruno runner. |
| GitHub Actions | Action versions referenced by the repository workflows. |

When Dependabot proposes an update, it creates a branch containing the change and opens a pull request. The same CI workflow checks the proposal. For example, a Node.js base image update for Bruno is checked by the test-tool image scan and by suites that run Bruno.

A maintainer reviews the changed files and CI results, then decides whether to merge. Merging triggers a push to `main` and another CI run on the integrated revision. If Dependabot finds no eligible updates, it opens no pull request.
