# Monster Tamers frontend

Apache serves this static HTML/CSS/JavaScript application over HTTPS in a
separate container on the `bridge` network. The browser sends API calls only
to the Gateway at `https://localhost:8000`. The Apache container has no access
to the database networks.

See the [main README](../README.md) for build, certificate and startup commands.
Open the application at `https://localhost:8080`.

The landing page supports account registration and login. `auth.js` sends
credentials to the Gateway over HTTPS using the OAuth2 password grant, stores
the JWT in the tab’s `sessionStorage` and clears the password fields.
`api-client.js` and `gameplay.js` send the bearer token when requesting the
catalog, images, profile, collection, teams and encounters. A `401` response
requires a new login. **Sign out** clears the local token. The
backend determines encounter outcomes.

Tokens expire after five minutes. The system supports neither refresh tokens
nor immediate revocation. The server configures CSP, CORS and response headers.
The pages and the Docker image exclude the legacy `app.js` file.

`scripts/security-checks.py --code` runs ESLint with its security plugin and
`npm audit`. The lockfile pins dependency versions.

## Club Edition visual design

The catalog features 40 creatures inspired by clubs in the selected ranking,
including 6 epic, 12 rare and 22 common monsters. Cards use the catalog’s IDs
and stats. `club-cards.css` defines metallic frames and midnight-blue card
backgrounds. `club-theme.css` gives the site and login page slate-blue panels
and gold accents. Three local illustrations accompany the original login form.

Players see their lineup before starting an encounter. Opponents appear on
the results screen only after completion. Cards show the stats captured at
the start of the encounter, with upgrades listed separately. Images come
from the authenticated Catalog endpoint. Fonts and their licenses are bundled
locally in `assets/fonts`.

See the [test guides](../backend/tests/test_guides/) for catalog, JPEG and
password policy checks. A separate frontend checklist covers visual CSS
rendering beyond the scope of the API suites.
