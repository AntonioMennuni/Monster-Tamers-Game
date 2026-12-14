# Service responsibilities, data and encounter recovery

The backend runs eleven containers. Six host the application services (Gateway, Auth, Catalog US-10, Collection US-06, Encounters US-14 and Players) and five run MySQL. The Gateway has no database. Apache is built and started separately on Docker’s `bridge` network and belongs to no backend network. The browser sends all API calls to the Gateway at `https://localhost:8000`. The frontend is available at `https://localhost:8080`.

| Service | Container / database | Data network | Volume |
|---|---|---|---|
| Auth | `mysql-auth` / `auth_db` | `auth-data` | `mysql-auth-data` |
| US-06 | `mysql-us06` / `us06_db` | `us06-data` | `mysql-us06-data` |
| US-10 | `mysql-us10` / `us10_db` | `us10-data` | `mysql-us10-data` |
| US-14 | `mysql-us14` / `us14_db` | `us14-data` | `mysql-us14-data` |
| Players | `mysql-players` / `players_db` | `players-data` | `mysql-players-data` |

Each internal data network connects only the owning service and its MySQL instance. The Gateway connects only to the `services` REST network and publishes the only backend port on the host. Services exchange external IDs through APIs. There are no cross-service database queries or foreign keys.

## Responsibilities

- **Gateway** exposes public APIs, verifies the JWT and forwards the original bearer token to the destination service. Each service also verifies the token, role, scope and resource ownership locally. The Gateway neither calculates game effects nor stores authentication sessions.
- **Auth** stores accounts, password hashes and roles in its own MySQL database. It handles registration, credential verification and the OAuth2 password grant. It signs RS256 JWTs valid for 300 seconds and issues service tokens for internal communication. Only Auth holds the private key. Other services verify tokens using the public key without per-request introspection.
- **Catalog (US-10)** owns the 40 monsters and their base stats. Club names and portraits provide the visual identity for each catalog entry. The database holds monster data and fallback SVGs. The service image bundles JPEGs served by a protected endpoint. The build includes the catalog source file to avoid file bind mounts on Google Drive paths. Rebuild the image after editing that file. Gateway, US-06 and US-14 share the same catalog routes. Roles distinguish user requests from internal calls.
- **Collection (US-06)** owns player collections and current monster stats. Only Auth can call its initialization route, which the Gateway does not expose. Internal operations apply rewards and upgrades and record receipts. US-06 applies all upgrades from one encounter in a single request and transaction, keeping an idempotency receipt for each monster.
- **Encounters (US-14)** owns teams, encounters, historical snapshots and reward delivery status. It validates team size and ownership, draws opponents from the catalog and determines outcomes and upgrades. It asks Players to calculate and credit XP, selects reward monsters and coordinates delivery through US-06.
- **Players** owns profiles, cumulative XP and the idempotent credit ledger. It alone converts results to XP (50 for a win, 25 for a draw, 0 for a loss) and reports newly crossed reward thresholds to US-14. US-14 tracks reward selection and delivery. Players creates no profiles at startup. During login, Auth provisions the profile and requests a starter collection from US-06. Auth handles passwords and authentication.

REST calls use HTTPS with self-signed certificates. MySQL connections use TLS with certificate and server identity verification. Each service accesses only its own data store and uses authorized APIs for operations on other data.

The internal profile creation API supports provisioning and tests. Only authorized roles can call it. The Gateway exposes public account registration separately and keeps the profile creation API private. IDs in public paths grant no permissions.

## Login and decentralized verification

The Gateway forwards `POST /register` to Auth, which creates the account only. On the first `POST /token`, Auth verifies credentials, provisions the profile through Players and a collection of three common monsters through US-06, then issues the token. On subsequent logins the same provisioning calls recognize existing data and preserve progress. The frontend automatically signs the player in after successful registration. These are two separate API calls with a single credential entry.

The browser stores the JWT and `player_id` in the tab’s `sessionStorage` and sends `Authorization: Bearer <JWT>` to the Gateway. Authentication uses no cookies. Both the Gateway and the destination service verify signatures, claims and permissions locally. Players can only manage their own progress. US-06 and US-14 obtain internal tokens from Auth through `client_credentials`. Auth signs its own token for profile and collection provisioning. User tokens cannot authorize arbitrary XP credits or rewards.

A missing, invalid or expired token produces `401`. Insufficient permissions produce `403`. **Sign out** clears local credentials and returns to the login page while preserving saved progress. The system has no immediate token revocation or refresh tokens. An issued JWT remains valid until its five-minute expiration.

## Teams and game rules

The game routes below belong to Encounters. Browser requests go through the Gateway with the `/api/v1` prefix. The `/internal` routes remain private.

`PUT /players/{player_id}/team` replaces the entire lineup, allowing players to add, remove or replace monsters. Players can save an empty draft but need at least one monster to start an encounter. The backend rejects teams with more than three entries, duplicates or unowned monsters. Every new encounter reads the current stats from US-06.

To simulate a match, US-14 waits a random interval between zero and one second before calculating a new outcome. Replaying a request retrieves the stored encounter without another delay. Component test Compose environments set this delay to zero.

The opposing team has the same size as the player’s team. Its monsters are distinct and exclude all members of the player’s team. Matchmaking compares team totals and randomly selects a team within 25% of the player’s score. The tolerance rounds half up and has a minimum of 1. If no team qualifies, matchmaking chooses among the closest teams by score. Each monster’s score is a weighted average with weights 7, 6, 3 and 5. The service rounds each score before adding the team total. All rounding uses integer arithmetic and rounds ties up.

Players awards 50 XP for a win, 25 for a draw and 0 for a loss. Encounters determines the outcome and calculates upgrades as 10%, 5% or 2% of the score difference, depending on the rarity of the player’s monster. US-06 caps each stat at the maximum for its rarity. Draws and losses grant no upgrades.

## Reward thresholds

Players compares `xp_before // 150` with `xp_after // 150` and reports newly crossed thresholds to US-14. Players keep their XP. Both a win from 125 to 175 XP and a draw from 125 to 150 XP earn the first reward. Checking only `XP % 150 == 0` would miss the first case. The reference to multiples in the rules means that each newly reached or crossed threshold earns a reward.

One MySQL transaction locks the player row, records the XP event and updates the total. The event key is `(player_id, encounter_id)`. When US-14 retries the same credit, Players reconstructs the original thresholds from the event record without granting XP again. Players has no pending rewards table.

For each new threshold, US-14 selects a rarity using weights of 70/25/5, considering only rarities with unowned monsters. It then draws uniformly from the available monsters of that rarity. If the player owns the full catalog, US-14 records the reward as `exhausted` locally to avoid duplicates. It saves the selection in its database **before** requesting delivery from US-06.

## Encounter lifecycle and retries

1. Players can select **Save team**. The client also saves the team before starting an encounter. It then sends `POST /players/{id}/encounters` with a unique `request_id`. The client supplies no scores, outcomes, XP, opponents or rewards.
2. US-14 serializes operations per player with a named MySQL lock tied to the connection. The lock is also released if the process exits.
3. Before requesting remote effects, US-14 saves a `pending` encounter with team snapshots, scores, outcome, upgrades and request ID.
4. US-14 sends all upgrades to US-06 in one request. US-06 applies them together in one transaction. US-14 then sends only the outcome and encounter ID to Players to calculate and credit XP. Players returns the XP awarded and newly crossed thresholds. It neither tracks reward status nor waits for delivery confirmation. Each request uses a stable identifier. Each service records the effect and receipt in the same local transaction.
5. For each threshold returned by Players, US-14 saves the reward selection and requests delivery through US-06. The stable operation ID lets US-06 recognize duplicate deliveries. Players receives no confirmation.
6. Once all effects are complete, US-14 marks the encounter `completed` and returns 201 on creation or 200 on replay.

If a dependency fails after the encounter is saved, the service returns 202 with a `pending` encounter and `last_error`. Players must complete that encounter before starting another or changing their team. Repeat the original POST with the same `request_id` or send `POST /encounters/{id}/resolve` with `{}` to resume processing without redrawing opponents or rewards. GET requests leave data unchanged.

If a response is lost after delivery, US-06 recognizes the retry through its idempotency receipt. For a repeated XP credit with the same `encounter_id`, Players returns the same total and thresholds without crediting XP twice. US-14 stores the reward choice and delivery status for explicit recovery through the API or UI. Recovery requires a request because there is no background worker. Each service commits locally, so some effects may already be visible during `pending`. Clients must wait for completion before treating the encounter as finished.

## API contracts

Each service keeps its OpenAPI specification in `backend/<service>/openapi.yaml` using JSON syntax that is also valid YAML. The [README](../README.md) contains startup and test commands. The `architecture.png` diagram and threat model describe services and trust boundaries. See `ms _architecture_and_comm.txt` for detailed flows.
