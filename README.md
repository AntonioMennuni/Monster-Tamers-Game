# Monster Tamers

## 1. Team

**Team name:** GASER

| First name | Last name | Email |
|---|---|---|
| LUIGI | MILONE | l.milone@studenti.unipi.it |
| ANTONIO | MENNUNI | a.mennuni@studenti.unipi.it |
| CLUDIO | CINGILLO | c.cingillo@studenti.unipi.it |
| STEFANO | SANTOMAGGIO | s.santomaggio@studenti.unipi.it |

## 2. Architecture and implementation status

The browser sends all API requests to the HTTPS Gateway at `localhost:8000`. Apache serves the frontend in a separate container on Docker’s `bridge` network, outside the backend Compose network. The backend enforces game rules and calculates outcomes, XP and rewards.

![Project architecture](docs/architecture.png)

The diagram shows six application services, including Auth, and five dedicated databases. The [threat model](THREAT_MODEL.md) describes trust boundaries and controls for authenticated requests. See [system-design.md](docs/system-design.md) for service responsibilities and recovery, and [access and communication flows](<docs/ms _architecture_and_comm.txt>) for service interactions.

| Service | Responsibilities and persistent data | Dedicated database |
|---|---|---|
| Gateway | Routing, JWT verification, ownership and scope checks, auditing | None |
| Auth | Registration, credentials, roles and JWTs | `mysql-auth` |
| Catalog US-10 | Catalog of 40 monsters, stats and images | `mysql-us10` |
| Collection US-06 | Owned monsters, upgrades, rewards and idempotent receipts | `mysql-us06` |
| Players | Profiles, cumulative XP and idempotent XP credits | `mysql-players` |
| Encounters US-14 | Teams, simulation, snapshots, history and recovery | `mysql-us14` |

The backend runs eleven containers, **six application containers and five MySQL instances**. Only the Gateway publishes a backend port. Each database has its own credentials, volume and data network. Only its owning service can access it. Auth provisions profiles and collections through HTTPS APIs.

Teams contain one to three monsters. Scoring uses weights of 7/6/3/5. Encounters determines the outcome. Players awards 50 XP for a win, 25 for a draw and 0 for a loss. It reports every 150 XP threshold crossed, and players keep their XP. Encounters selects the reward and Collection records ownership. Remote operations are idempotent. Use `/resolve` to resume a `pending` encounter.

The 40 monster cards feature club-inspired names and 3D portraits. The cards use the catalog’s IDs, stats and rarities and follow the same game rules. Players see their lineup before the encounter. Opponent cards appear in the results, which show starting stats and upgrades separately.

## 3. Security and authentication

### Transport, input and data protection

- The browser, Gateway and microservices communicate over HTTPS. MySQL connections use verified TLS. Each endpoint has a self-signed certificate with its hostname in the SAN. Callers verify the certificate bundle and keep TLS verification enabled throughout.
- **Every microservice** validates input, including direct requests. Checks include a 16 KiB body limit, finite JSON numbers, unique keys, bounded nesting and list sizes, printable text, maximum lengths and allowlists for identifiers and parameters. Services reject invalid input with `400` or `413` instead of silently rewriting it.
- Parameterized SQL queries keep names, passwords and other inputs separate from executable SQL.
- Fernet encrypts Auth accounts (username, password hash and roles), profile names, teams, encounter snapshots and effect receipts using separate keys per service. Services verify encrypted records before reading them, reject corrupted records and return decrypted content to authorized callers.
- Auth uses **scrypt hashing, random salts and constant-time comparisons**. The encrypted record stores the password hash. Unknown usernames and incorrect passwords produce the same error. Auth runs scrypt even for unknown usernames.
- Docker secret files hold MySQL passwords, Fernet keys, JWT keys and service credentials. Source code and Compose files provide no default production credentials.
- Public catalog data and metadata needed for queries and indexes remain in plaintext. These include IDs, numeric XP, current stats and `pending/completed` status. Application encryption covers selected fields rather than entire MySQL volumes.

### OAuth2 and decentralized verification

The project requires the **Resource Owner Password Credentials Grant** (RFC 6749, section 4.3). `POST /token` accepts an `application/x-www-form-urlencoded` form with `grant_type=password`, `username`, `password` and optional `scope`. It also accepts the JSON body used in the teaching examples. OpenID Connect is outside the scope of this implementation.

Auth issues **RS256 JWT access tokens valid for 300 seconds** with `iss`, `aud`, `sub`, `iat`, `exp`, `roles`, `scope` and `jti`. Only Auth mounts the private key. The Gateway and services **locally** verify the signature, fixed RS256 algorithm, issuer, audience, expiration, claims, role, scope and resource ownership. This avoids token introspection on every request. The Gateway forwards the original bearer token and the destination service repeats the checks.

| Identity | Permissions |
|---|---|
| `player` | Browse the catalog and manage personal game progress |
| `viewer` | Browse the catalog only |
| `admin` | Provision accounts and fixtures. Only the administrative CLI can assign this role |
| `service:us06` | Read the catalog to assign starter monsters |
| `service:us14` | Read the catalog and apply effects through Players and Collection |
| `service:auth` | Provision profiles and collections idempotently at login |

US-10 shares the same routes (`/monsters`, `/monsters/{monster_id}` and the image route) across the Gateway, US-06 and US-14. The policy authorizes `player` and `viewer` for user requests and `service:us06` and `service:us14` for internal calls, avoiding duplicate routes under `/internal/monsters`.

Public registration always assigns the `player` role. Clients cannot select roles. Changing the ID in a URL cannot grant access to another account. Players cannot call internal APIs to award themselves XP, monsters or upgrades. Missing or invalid credentials or tokens produce `401` with a Bearer challenge. Insufficient permissions, scope or ownership produce `403`. The token endpoint follows the lab convention of returning `401 invalid_grant` for incorrect credentials.

US-06 and US-14 each use their own random credential with `client_credentials` to obtain a service token and cache it until renewal. Services verify these JWTs locally. Players cannot request internal roles.

The frontend sends the password only during registration and login. It stores the JWT in the current tab’s `sessionStorage` and includes a bearer header even when fetching protected images. **Sign out** removes the token from the tab. There are no refresh tokens or revocation list. Issued access tokens remain valid until their five-minute expiration, including after a role change or account deletion.

### Auditing and automated checks

Gateway and Auth log JSON events with a UTC timestamp, verified identity, operation and outcome. Logs exclude request bodies, passwords, tokens and query strings. Services limit and escape external input and disable raw HTTP logging. Players records a structured profile read event that the fault test coordinator also uses.

Login requests are rate-limited locally (`429`, `Retry-After`). Distributed protection against volumetric attacks requires additional controls. Application, frontend and database containers run as non-root users.

The [CI workflow](.github/workflows/ci.yml), also available in [docs/workflows](docs/workflows/ci.yml), runs the following checks.

1. pytest and Bruno suites. For T12, [verify-audit-logs.py](backend/tests/verify-audit-logs.py) exercises registration, successful and rejected logins, and allowed and denied reads. It searches all eleven backend containers’ logs for test passwords and the issued JWT.
2. Bandit scans Python code. pip-audit checks direct and transitive dependencies for each service.
3. ESLint runs JavaScript security checks alongside `npm audit`.
4. For T14, CI rejects any Git-tracked file under `backend/secrets/`, including files added by force. Trivy scans the repository and separately checks built images for recognizable secrets at every severity level.
5. The **HIGH/CRITICAL image check** fails the job on a failed scan and includes vulnerabilities without a fix by omitting `--ignore-unfixed`.

For T17, the workflow repeats the scans every Monday at 04:17 UTC on the default branch. For scheduled or manual runs, set the GitHub variable `DEPLOYED_IMAGES` to scan images deployed from a registry. Use one pullable `image@sha256:digest` reference per line. With an empty variable, the scan covers images rebuilt from the project.

Requirements files and the package lockfile pin dependencies. See the [Dependabot configuration](.github/dependabot.yml). Enable alerts and security updates in the GitHub repository settings. Scan results apply to the images and vulnerability database used in that run. Repeat the checks after updates and before submission.

## 4. OpenAPI

The OpenAPI 3.1 specifications use JSON syntax compatible with YAML. They cover bearer JWTs, authorization errors, registration and the password grant.

- [Gateway](backend/gateway/openapi.yaml)
- [Auth](backend/auth/openapi.yaml)
- [Catalog](backend/us10/openapi.yaml)
- [Collection](backend/us06/openapi.yaml)
- [Players](backend/players/openapi.yaml)
- [Encounters](backend/us14/openapi.yaml)

Game APIs use the `/api/v1` prefix. The `/register`, `/token` and `/health` routes are separate. Auth and internal APIs expose no host ports.

## 5. Getting started

Start Docker Desktop or Docker Engine with Linux containers. Use Compose >= 2.24.4 and an internet connection for the first build. Local pytest runs and security analysis require Python >= 3.12. Run commands from the project root. Docker commands work across platforms. Separate examples cover differences in Windows and Linux/macOS shell syntax.

### Certificates, keys and passwords

Windows:
```powershell
.\scripts\make-secrets.ps1
```

Linux/macOS:
```sh
sh scripts/make-secrets.sh
```

The script uses Python with cryptography when available and a Docker helper otherwise. It supports Google Drive through `docker cp`, generates random secrets and preserves existing data keys. Git and Docker images exclude `backend/secrets`.

**Migrate the data before deleting or regenerating Fernet or lookup keys.** Store protected copies with your backups. Use `make-secrets.ps1 -Force` on Windows or `sh scripts/make-secrets.sh --rotate-tls` on Linux/macOS to rotate TLS certificates only. Both commands preserve JWT and data keys. Planned JWT rotation requires replacing the key pair, recreating the services and logging in again.

Explicit project names keep Docker volume names independent of the local copy’s path.

For local browser access, trust only the project certificates.

Windows:
```powershell
Import-Certificate -FilePath .\backend\secrets\apache\server.crt -CertStoreLocation Cert:\CurrentUser\Root
Import-Certificate -FilePath .\backend\secrets\gateway\server.crt -CertStoreLocation Cert:\CurrentUser\Root
```

macOS

```sh
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain backend/secrets/apache/server.crt
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain backend/secrets/gateway/server.crt
```

Linux:
```sh
sudo install -m 0644 backend/secrets/apache/server.crt /usr/local/share/ca-certificates/monster-tamers-apache.crt
sudo install -m 0644 backend/secrets/gateway/server.crt /usr/local/share/ca-certificates/monster-tamers-gateway.crt
sudo update-ca-certificates
```

### Backend

```sh
docker compose -f backend/docker-compose.yml up --build -d --wait --wait-timeout 240
docker compose -f backend/docker-compose.yml ps
```

Expect eleven `healthy` containers and a health response of `status: ok`. MySQL runs in Docker. The backend initializes the schemas and catalog automatically. Registration creates an account and login provisions the profile and starter collection. Startup creates no demo players. Any demo records already stored on persistent volumes remain until an explicit database reset.

Older volumes retain their original MySQL passwords. Moving credentials into secret files leaves existing database accounts unchanged. Before reusing an older deployment, update the MySQL account passwords while preserving the keys and data. Avoid `down --volumes` when troubleshooting credentials for data you want to keep.

**Resetting all backend databases permanently deletes accounts, collections, XP and history.** To reset the databases and rebuild the backend, run the following commands.

```sh
docker compose -f backend/docker-compose.yml down --volumes --remove-orphans
docker compose -f backend/docker-compose.yml up --build -d --wait --wait-timeout 240
```

The first command deletes the MySQL volumes. The second rebuilds and starts the backend and initializes the schemas and catalog again. The reset preserves certificates, local secrets and the separate frontend.

### Frontend

Windows:
```powershell
docker build -t monster-tamers-frontend ./frontend
docker run --rm --name monster-tamers-frontend --network bridge -p 127.0.0.1:8080:8080 `
  --mount "type=bind,source=$($PWD.Path)\backend\secrets\apache\server.crt,target=/run/secrets/server.crt,readonly" `
  --mount "type=bind,source=$($PWD.Path)\backend\secrets\apache\server.key,target=/run/secrets/server.key,readonly" `
  monster-tamers-frontend
```

On Windows PowerShell, the Docker command uses the backtick (`` ` ``) for line continuation and `$PWD.Path` for the current directory.

Linux/macOS:
```sh
docker build -t monster-tamers-frontend ./frontend
docker run --rm --name monster-tamers-frontend --network bridge \
  -p 127.0.0.1:8080:8080 \
  --mount "type=bind,source=$(pwd)/backend/secrets/apache/server.crt,target=/run/secrets/server.crt,readonly" \
  --mount "type=bind,source=$(pwd)/backend/secrets/apache/server.key,target=/run/secrets/server.key,readonly" \
  monster-tamers-frontend
```

Open **https://localhost:8080**, register and sign in. Usernames must contain 3–32 ASCII characters (`A-Z`, `a-z`, digits, `_`, `.` or `-`). Passwords must contain 15–128 printable characters. Spaces are allowed. Uppercase letters, digits and symbols are optional. Auth rejects common passwords, passwords matching the username and short repeated sequences. See [PASSWORD_POLICY.md](backend/auth/PASSWORD_POLICY.md) for the local blocklist and its source.

The first login provisions a profile and three common monsters. Players can browse the catalog and collection, build a team, start encounters, check XP and history, and recover a pending encounter. Sign in again after five minutes.

### Progress for two players

After registration and first login, each player has a profile, three common monsters and an empty history. Each can save a different team using monsters from their own collection. If the first player tries to select a monster owned only by the second, the service returns HTTP 400 (`invalid_team`) and preserves the previous team.

When the first player completes an encounter, the result appears in their history. A win earns 50 XP, a draw 25 and a loss 0. At 150 XP, the player receives a new monster, keeps the XP and sees the next threshold at 300. The second player’s team, collection, XP and history remain independent until they play their own encounters.

After signing in again, each player can check their XP and next threshold in the profile, rewards in the collection, saved lineup in the team view and past encounters in the history.

## 6. Testing

### Unit tests

See the [unit test guide](backend/tests/test_guides/UNIT_TESTS.md).

### Component tests

See the [component test guide](backend/tests/test_guides/COMPONENT_TESTS.md).

### Integration tests

See the [integration test guide](backend/tests/test_guides/INTEGRATION_TESTS.md).

### Attack scenarios and access control with Bruno

See the [API security test guide](backend/tests/test_guides/SECURITY_TESTS.md). The unit test guide covers security unit tests.

### Load tests

See the [load test guide](backend/tests/test_guides/LOAD_TESTS.md).

### Local and CI security analysis

See the [security analysis guide](backend/tests/test_guides/SECURITY_ANALYSIS.md) for code, dependency and Docker image checks.

## 7. Limitations and design decisions

The STRIDE model classifies 15 scenarios as `Covered` within the verified scope and 3 as `Partial`. The partial scenarios concern token revocation (T15), login availability (T13) and log integrity (T11).

- JWT verification is decentralized. The system has no immediate revocation or refresh tokens.
- Login limits apply per process. Distributed protection and defenses against volumetric attacks require additional controls sized using real measurements.
- Docker captures logs on standard output. A host administrator can modify them.
- Keys reside in local secret files without a KMS. Protect the host, backups and secrets directory.
- Encounters support recovery. Some effects may already be visible during `pending`. Receipts and snapshots prevent duplicates on retry.
- [THREAT_MODEL.md](THREAT_MODEL.md) lists STRIDE threats, controls, tests and residual risks.
