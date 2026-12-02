# Monster Tamers Threat Model

This document describes the current implementation and its residual limitations;
it is not a security certification.

## Data flows and trust boundaries

```mermaid
flowchart LR
  U([Player])
  subgraph CLIENT[Browser and frontend isolated from the backend network]
    F[Apache HTTPS :8080 and JavaScript]
  end
  subgraph EDGE[Published backend port]
    G[Gateway HTTPS :8000]
  end
  subgraph REST[Internal services network - HTTPS]
    A[Auth - signs JWTs]
    C[Catalog]
    O[Collection]
    P[Players]
    E[Encounters]
  end
  subgraph DATA[Five separate private data networks - TLS and dedicated credentials]
    DA[(mysql-auth)]
    DC[(mysql-us10)]
    DO[(mysql-us06)]
    DP[(mysql-players)]
    DE[(mysql-us14)]
  end
  U -->|1 HTTPS page| F
  F -->|2 Browser: registration or password grant over HTTPS| G
  G -->|3 Credentials over HTTPS| A
  A -->|4 Encrypted accounts and scrypt hashes over TLS| DA
  A -.->|5 RS256 JWT| G
  G -.->|5 RS256 JWT| F
  F -->|6 HTTPS API request with bearer token| G
  G -->|7 Original bearer token - local verification| C
  G -->|7 Original bearer token - local verification| O
  G -->|7 Original bearer token - local verification| P
  G -->|7 Original bearer token - local verification| E
  A -->|8 Provisioning with service:auth identity| P
  A -->|8 Collection initialization| O
  O -->|9 Catalog request with service:us06 identity| C
  E -->|10 Catalog request with service:us14 identity| C
  E -->|10 Authorized reads and effects| O
  E -->|10 Profile read and XP credit| P
  O -->|11 TLS - own data and receipts| DO
  P -->|11 TLS - own profiles and XP| DP
  C -->|11 TLS - public catalog| DC
  E -->|11 TLS - encrypted teams and history| DE
```

The frontend is not connected to the REST network: arrows from the frontend
represent calls made by JavaScript running in the browser. Outside the runtime
are the repository, secrets generator, and pipeline.


## Assets

- A1: user credentials, usernames, roles, and profile names.
- A2: access tokens, RSA private key, Fernet keys, and HMAC index of usernames.
- A3: integrity of collections, XP, teams, encounters, and rewards.
- A4: MySQL credentials, volumes, and backups.
- A5: availability of login and game APIs.
- A6: audit events and evidence of who performed an operation.
- A7: source code, dependencies, images, and deployment workflows.


## Attack surfaces

Registration/login forms, Gateway endpoints, internal endpoints
reachable from the services network, TLS channels, MySQL databases, secret files,
browser sessionStorage, repository, and CI pipeline.


## Trust boundaries

Browser <-> Gateway; Gateway <-> services; service <-> owned database;
service <-> service; operator machine <-> runtime; source code <-> distributed images.

A trust boundary marks a change in trust between two components. Communication across it may flow in both directions; the <-> symbol indicates this bidirectional exchange.

For example, trust changes between the browser and the API Gateway because the browser is controlled by the user and can send modified or unauthorized requests. The Gateway is part of the system and must verify the token and permissions before forwarding them.
The boundary does not mean every request is malicious. It means the Gateway must not automatically trust data received from the browser, even when HTTPS protects the communication. This is a general concept.  
  
  
## STRIDE: threat, control, and test

STRIDE is a model for classifying security threats:

- **S — Spoofing:** pretending to be another user or service.
- **T — Tampering:** modifying data or requests without authorization.
- **R — Repudiation:** denying an action when reliable evidence is unavailable.
- **I — Information Disclosure:** exposing information to someone who should not have access to it.
- **D — Denial of Service:** making a service unavailable or slowing it down.
- **E — Elevation of Privilege:** gaining permissions beyond those granted.

`Covered` means that a control and a specific test are present. `Partial` indicates
an explicit limitation; a risk is not considered covered merely because a static
analysis tool does not report it.

| ID | STRIDE and component | Concrete threat | Control | Evidence | Status |
|---|---|---|---|---|---|
| T1 | S, login | An attacker distinguishes existing users or guesses passwords | scrypt with salt, dummy hash, same error, request limit | `test_wrong_login_does_not_disclose_account_or_password`, Bruno security/06 | Partial: distributed attempts and stolen passwords remain possible |
| T2 | S/T, bearer token | A client modifies a JWT, uses `alg none`, HS256, or another key | Fixed RS256, expected public key, mandatory signature | `test_unsigned_and_foreign_signed_tokens_fail`, Bruno security/09 | Covered |
| T3 | S/E, claims | A client uses an expired token, one without `exp`, or one meant for another system | Local verification of exp/iat/iss/aud/sub/roles/scope | `test_invalid_claims_are_rejected`, `test_required_claim_cannot_be_omitted`, Bruno security/10 | Covered |
| T4 | E, personal data | A player changes `player_id` in the path | Owner/sub comparison in every service | `test_player_cannot_read_another_players_data`, Bruno security/05 | Covered |
| T5 | E, internal APIs | A player grants themselves XP, upgrades, or rewards | `service:us14` and `admin` roles; no Gateway route for internal effects | `test_user_token_cannot_assign_progress` | Covered |
| T6 | E, registration/scope | A client requests the admin role or uses a catalog scope on game APIs | Roles chosen by the server and scopes verified | `test_scope_can_limit_an_otherwise_valid_player`, Bruno security/08 and /16 | Covered |
| T7 | T/D, JSON | NaN, infinity, duplicate fields, or oversized structures bypass validation | Strict parser, numeric limits, size and depth limits | `test_hostile_json_is_rejected_at_each_boundary`, `test_body_size_limit_is_enforced`, Bruno /11-/15 | Covered |
| T8 | T, identifiers/database queries | A parameter becomes part of a query or selects an arbitrary resource | Allowlists, ranges, and parameterized queries | `test_query_parameters_are_allowlisted`, component suite with invalid IDs/amounts | Covered for tested cases; review new queries |
| T9 | I/T, data at rest | A volume reader sees names, accounts, or snapshots, or alters ciphertext | Fernet with external keys and per-resource context | `test_ciphertext_hides_data_and_detects_tampering`, `test_encrypted_profile_is_decrypted_only_for_api`, receipt tests | Partial: indexed metadata and game counters remain plaintext |
| T10 | I/S, network | An intermediary reads credentials or impersonates a service | HTTPS/TLS with CA and hostname verification; MySQL rejects non-TLS TCP | `test_tls_configuration.py`, `backend/tests/tls_probe.py` | Covered on verified channels; protect bundle distribution |
| T11 | R, API/login | A user denies an operation or forges a log entry | JSON audit, verified identity, length limits, and escaping | `test_gateway_audit_identifies_denied_operation_without_secrets`, `test_audit_cannot_be_split_by_control_characters` | Partial: the host administrator can alter logs |
| T12 | I, audit | Passwords, JWTs, or queries appear in logs | No body/query/header in logs; raw HTTP logging disabled | `test_wrong_login_does_not_disclose_account_or_password`, Gateway audit tests | Covered for application events; review every new log |
| T13 | D, authentication | Many scrypt computations exhaust resources or block login | Local rate limit, body/password limits, 429 and Retry-After | `test_body_size_limit_is_enforced`; `test_authentication_rate_limit_returns_retry_after` | Partial: per-process limit, no distributed/volumetric defense |
| T14 | I/E, secrets | A key ends up in the repository or an image | gitignore/dockerignore, explicit copies, per-service secrets, Trivy scans | `scripts/security-checks.py --code`, image scans | Partial: compromised host or backups expose secret files |
| T15 | S/E, replay | A stolen token or changed role remains usable | Short-lived bearer token, TLS, ownership and scope checks | Expired JWT and ownership tests | Partial: valid until exp; no immediate revocation |
| T16 | T, rewards | A network retry duplicates credits or changes the reward | request_id, receipts, snapshots, and reward choice persisted before delivery | Integration failure/recovery suite and `test_encounter_recovery.py` | Covered for tested scenarios |
| T17 | T/E, dependencies | A vulnerable dependency or image reaches delivery | Pinned versions, pip-audit/npm audit, Trivy HIGH/CRITICAL gate, Dependabot | `ci.yml` workflow and local script | Partial: a new advisory requires another run |
| T18 | E, containers | A compromised process gains unnecessary privileges | Non-root users, private DB ports, only required keys | Compose configuration, configuration scans, and UID verification | Partial: Docker kernel and host remain trusted |


## Residual risks and decisions

| Reference | Residual likelihood / impact | Decision and rationale |
|---|---|---|
| T1/T13 | Medium / medium-high: public endpoint and intentional scrypt cost | Local mitigation is present; before Internet exposure, add distributed limits per account/source and monitor them through audit. |
| T9 | Low / medium: requires database or backup access | Accept indexed metadata and counters in plaintext in the prototype; private accounts, names, and snapshots are encrypted. Review before adding personal data. |
| T11 | Low / high: requires host privileges | The evidence gap is addressed with audit and tests. Before external deployment, send logs to a collector the application cannot rewrite. |
| T14 | Low / high: requires access to the operator machine | Secret files are outside Git and images, with different keys per service. Protect backups; move keys to a KMS/vault for a public service. |
| T15 | Medium / medium: an attacker must first steal a bearer token | Accept up to five minutes of residual validity to preserve the chosen decentralized verification. Reconsider if immediate blocking is needed. |
| T17 | Medium / high: external dependency | Run gates on every push/PR and before delivery; enable GitHub alerts and apply updates only with passing regressions. No HIGH/CRITICAL CVE is automatically silenced. |
| T18 | Low / high: requires a foothold or host bug | Non-root runtime and DB separation; keep Docker/host updated. mTLS/KMS are not implemented in the prototype. |


## Operational management and updates

- User passwords: only salted scrypt hashes, included in the encrypted Auth record.
- Keys: generated randomly and stored outside images; do not delete them together
  with volumes whose data must be retained. TLS, JWT signing, and data encryption
  use different keys.
- TLS rotation: run the generator with `--rotate-tls` / PowerShell `-Force`, then
  recreate services and update browser trust. This does not rotate data keys.
- JWT rotation: replace the key pair, recreate resource servers, and log in again.
  Tokens signed by the old key become invalid once all servers use the new key.
- Fernet/lookup rotation: requires migration and backup; the generator preserves
  existing keys to prevent accidental data loss. No automatic rotation is performed.
- Incident response: isolate the affected service, preserve audit/reports and backups,
  replace exposed keys, restore verified data, and rerun the tests.
- Component-test admin tokens use a different RSA key pair. Fixtures are not real
  user credentials and are not accepted by the ordinary backend.