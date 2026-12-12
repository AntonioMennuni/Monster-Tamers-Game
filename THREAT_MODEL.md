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
service <-> service; deployment host <-> runtime; source code <-> distributed images.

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

Of the 18 scenarios below, 15 are covered within the stated test scope. T11 (audit integrity), T13 (login availability) and T15 (token revocation) remain partial.

`JWT claim key`: `exp` = expiration time; `iat` = issued-at time; `iss` = issuer; `aud` = intended audience; `sub` = subject identity; `roles` = assigned roles; `scope` = permitted operations.

| ID | STRIDE and component | Concrete threat | Control | Test | Status |
|---|---|---|---|---|---|
| T1 | S, login | An attacker distinguishes existing users or guesses passwords | Salted scrypt password hashing, dummy hash for unknown users, uniform login error, and request limiting | `test_passwords_use_salt_and_verify_in_constant_time`; `test_wrong_login_does_not_disclose_account_or_password`; `test_authentication_rate_limit_returns_retry_after`; Bruno `backend/tests/bruno/security/06.yml` | Covered for uniform rejection, one real scrypt derivation with the stored or dummy salt, and local throttling. Exact response timing, distributed guessing and use of stolen credentials remain residual risks. |
| T2 | S/T, bearer token | A client modifies a JWT, uses `alg none`, uses a different algorithm, or signs using an invalid key | Fixed RS256, expected public key, mandatory signature | `test_unsigned_and_foreign_signed_tokens_fail`, `test_payload_changed_after_signing_is_rejected`; Bruno `backend/tests/bruno/security/09.yml` (`alg: none`) | Covered for unsigned tokens, unexpected algorithms, foreign keys and payload changes after signing. |
| T3 | S/E, claims | A client uses an expired token, omits a required claim, or supplies invalid identity/role/scope claims | Services locally validate required JWT claims (exp, iat, iss, aud, sub, roles, scope); the Gateway rejects expired tokens. | `test_invalid_claims_are_rejected`; `test_required_claim_cannot_be_omitted`; Bruno `backend/tests/bruno/security/10.yml` | Covered |
| T4 | E, personal data | A player changes `player_id` in the path | Owner/`sub` comparison at each protected service endpoint | `test_player_cannot_read_another_players_data`; Bruno `backend/tests/bruno/security/05.yml` | Covered |
| T5 | E, internal APIs | A player grants themselves XP, upgrades, or rewards | Internal effect routes require service/admin roles; no public Gateway route exposes internal effects | `test_user_token_cannot_assign_progress`; `test_collection_initialization_is_reserved_for_auth`; `test_player_progress_routes_exclude_auth_and_allow_their_consumers` | Covered |
| T6 | E, registration/scope | A client requests an admin role or uses a read-only catalog scope on game APIs | Roles are assigned by the server; requested scopes are checked and enforced | `test_registration_rejects_unprovisionable_or_privileged_fields`; `test_scope_can_limit_an_otherwise_valid_player`; Bruno `backend/tests/bruno/security/08.yml` and `16.yml` | Covered for the tested registration and scope cases |
| T7 | T/D, JSON | NaN, infinity, duplicate fields, control characters, or oversized structures bypass validation | Strict JSON parser, numeric and structural limits, and body-size limit | `test_hostile_json_is_rejected_at_each_boundary`; `test_body_size_limit_is_enforced`; Bruno `backend/tests/bruno/security/11.yml`–`15.yml` | Covered for the listed malformed and oversized inputs |
| T8 | T, identifiers/database queries | A parameter selects an invalid resource or reaches a query without validation | Allowlists, range/format validation, and parameterized SQL queries | `test_query_parameters_are_allowlisted`; component cases for invalid IDs and amounts in `backend/tests/bruno/{collection,encounters,players}` | Covered for tested inputs; review new query paths and parameters |
| T9 | I/T, data at rest | A volume reader sees protected account/profile/snapshot data or reassigns ciphertext to another owner | Fernet encryption with external keys and resource-specific authenticated context | `test_ciphertext_hides_data_and_detects_tampering`; `test_encrypted_profile_is_decrypted_only_for_api`; `test_ciphertext_cannot_be_reassigned_by_changing_owner_column`; `backend/tests/verify-storage.py` | Covered: all data classified as sensitive is encrypted and tested |
| T10 | I/S, network | An intermediary reads credentials or impersonates a service/database endpoint | HTTPS/TLS with CA and hostname verification; MySQL requires verified TLS for TCP connections | `test_database_connections_verify_server_certificate_and_identity`; `backend/tests/tls_probe.py` (trusted CA, untrusted certificate, hostname mismatch); `backend/tests/verify-storage.py` (MySQL TLS and plaintext rejection) | Covered on the tested channels; protect certificate-bundle distribution |
| T11 | R, API/login | A user denies an operation or forges an audit entry | Structured JSON audit events, verified identity, and escaping of control characters | `test_gateway_audit_identifies_denied_operation_without_secrets`; `test_audit_cannot_be_split_by_control_characters`; `test_audit_is_emitted_without_pytest_handlers` | Partial: tests verify emission and escaping, but an administrator can rewrite Docker stdout logs. Durable evidence requires a separately administered append-only destination. |
| T12 | I, audit | Passwords or bearer tokens appear in application audit logs | Audit events omit credentials and tokens; control characters cannot forge additional log lines | `test_wrong_login_does_not_disclose_account_or_password`; `test_gateway_audit_identifies_denied_operation_without_secrets`; `test_audit_cannot_be_split_by_control_characters` | Covered for application audit events and raw credential leakage in backend container output during the flows exercised by `backend/tests/verify-audit-logs.py`. External proxies, host logs and optional database query logging require separate checks. |
| T13 | D, authentication | Repeated scrypt computations exhaust resources or block login | Per-process request limit, request-body/password limits, HTTP 429 and `Retry-After` | `test_body_size_limit_is_enforced`; `test_authentication_rate_limit_returns_retry_after`; Bruno `backend/tests/bruno/security/17.yml`–`23.yml` (password-policy limits) | Partial: replicas keep separate counters and an upstream flood can exhaust capacity before Auth runs. A shared limiter and upstream capacity controls would need separate verification. |
| T14 | I/E, secrets | A key is committed to the repository or included in a built image | Secret/configuration scanning, image scanning, and exclusion of secret files from build contexts | CI `trivy-source-analysis` (`scripts/security-checks.py --trivy-source`, Trivy filesystem/config scans); CI `docker-image-build-and-scan` job (`scripts/security-checks.py --images`, Trivy image scans) | Covered for the repository and image delivery checks: CI rejects tracked files in backend/secrets/ and independently scans built images for recognizable secrets at all severities. The same image check applies to configured release digests. The local delivery check accepted the project index and Gateway image and rejected two disposable fixtures (a tracked secret-directory file and an image containing a private key). Historical commits, unrecognized secret formats, host access and backups remain residual risks. |
| T15 | S/E, replay | A stolen token or changed role remains usable | Short-lived signed bearer tokens, TLS, ownership checks, and scope enforcement | `test_invalid_claims_are_rejected`; `test_player_cannot_read_another_players_data`; `test_scope_can_limit_an_otherwise_valid_player`; Bruno `backend/tests/bruno/security/08.yml` and `10.yml` | Partial: each service verifies the signed claims locally and has no current revocation or role-change state. A stolen token can retain its original permissions until expiry (up to five minutes). |
| T16 | T, rewards | A network retry duplicates XP/upgrade effects or changes the selected reward | Stable request/operation IDs, receipts, encounter snapshots, and reward choice persisted before delivery | `test_encounter_recovery.py`; `test_effect_receipts.py`; Bruno encounter recovery cases `backend/tests/bruno/encounters/42.yml`–`49.yml` and collection batch cases `backend/tests/bruno/collection/22.yml`–`24.yml` | Covered for tested retry and recovery scenarios |
| T17 | T/E, dependencies | A vulnerable dependency or image reaches delivery | Dependency and static scans, HIGH/CRITICAL image gate, and Dependabot update proposals | CI jobs `python-static-analysis`, `python-dependency-analysis`, `javascript-analysis` and `trivy-source-analysis` (locally grouped under `scripts/security-checks.py --code`); `scripts/security-checks.py --images` (Trivy image scans) | Covered for known findings at scan time: push/PR gates and weekly rechecks of the default branch. For registry releases configure `DEPLOYED_IMAGES` with one pullable image@sha256 digest per line to include the deployed artifacts. Unpublished vulnerabilities and the time until remediation remain residual risks. |
| T18 | E, containers | A compromised process gains unnecessary privileges or reaches another service's database | Non-root application containers, private database networks/ports, and service-specific secrets | `backend/tests/verify-storage.py` checks PID 1 effective UID and network membership for six backend services and five databases, plus database port publication, authentication and TLS. | Covered for these runtime isolation checks. Host compromise and container escape remain residual risks. |  
  
## Residual risks and decisions

Likelihood / Impact  
High, Medium, Low

| Reference | Residual likelihood / impact | Decision and rationale |
|---|---|---|
| T1/T13 | Medium / medium-high: public endpoint and intentional scrypt cost | Local mitigation is present; before Internet exposure, add distributed limits per account/source and monitor them through audit. |
| T11 | Low / high: requires host privileges | Tests verify event creation and escaping. A host administrator can still alter the stored evidence. Before external deployment, send logs to a collector the application cannot rewrite. |
| T14 | Low / high: requires access to the deployment host | CI checks the Git index and scans repository contents and built images. Operators still have access to local keys; scanner coverage depends on recognizable patterns. Protect backups; move keys to a KMS/vault for a public service. |
| T15 | Medium / medium: an attacker must first steal a bearer token | Accept up to five minutes of residual validity to preserve the chosen decentralized verification. Reconsider if immediate blocking is needed. |
| T17 | Medium / high: external dependency | CI also runs each Monday at 04:17 UTC. Maintainers monitor failed Actions runs, inspect the uploaded reports, update affected dependencies or base images, rerun CI and redeploy. Keep the release digest inventory current when deploying from a registry. No HIGH/CRITICAL CVE is automatically silenced. |
| T18 | Low / high: requires an initial access or host bug | Non-root runtime and DB separation; keep Docker/host updated. |  
  
  

## Operational management and updates

This section describes how to maintain the system’s security over time. It covers password and key storage, rotation of TLS certificates and JWT and Fernet keys, incident response, and the separation between test credentials and production credentials.  

- User passwords: only salted scrypt hashes, included in the encrypted Auth record.
- Keys: generated randomly and stored outside images; do not delete them together
  with volumes whose data must be retained. TLS, JWT signing, and data encryption
  use different keys.
- TLS rotation: on Linux/macOS, run `bash scripts/make-secrets.sh --rotate-tls`; on Windows, run
  `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1 -Force`.
  Then recreate services and update browser trust. This does not rotate data keys.
- JWT rotation: replace the key pair, recreate resource servers, and log in again.
  Tokens signed by the old key become invalid once all servers use the new key.
- Fernet/lookup rotation: requires migration and backup; the generator preserves
  existing keys to prevent accidental data loss. No automatic rotation is performed.
- Incident response: isolate the affected service, preserve audit/reports and backups,
  replace exposed keys, restore verified data, and rerun the tests.
- Component-test admin tokens use a different RSA key pair. Fixtures are not real
  user credentials and are not accepted by the ordinary backend.
