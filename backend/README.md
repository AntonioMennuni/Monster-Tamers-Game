# Monster Tamers backend

See the [main README](../README.md) for secret generation, startup,
authentication, OpenAPI and commands for all test suites.

The backend includes Gateway, Auth, Catalog, Collection, Players and Encounters,
with five dedicated MySQL instances. Only the Gateway publishes HTTPS on port 8000.
Each service verifies RS256 JWTs and permissions locally. Service accounts
authenticate internal calls. Separate keys protect private data.
US-10 shares the `/monsters`, `/monsters/{monster_id}` and
`/monsters/{monster_id}/image` routes between requests forwarded by the Gateway
and internal calls from US-06 and US-14. Role checks distinguish callers,
avoiding duplicate endpoints under `/internal/monsters`.

Start Docker Desktop and run these commands from the project root.

```powershell
.\scripts\make-secrets.ps1
docker compose -p monster-tamers-project -f backend/docker-compose.yml up --build -d --wait
```

On virtual drives such as Google Drive or OneDrive, run `scripts/prepare-workspace.ps1`
first as described in the main README. The backend can run independently of the frontend.

Older volumes with default passwords require a MySQL credential migration.
Generating new credentials leaves existing accounts unchanged. Preserve the
volumes and encryption keys for existing data.

See [tests/test_guides](tests/test_guides) for detailed testing instructions.
Run `scripts/security-checks.py` from the repository root to perform security scans.
