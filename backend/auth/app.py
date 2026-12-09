# Auth service: OAuth2 password and client-credentials grants, RS256, TLS, and registration.
import os
import re
import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

import jwt
import mysql.connector
import requests
from flask import Flask, jsonify, request

import db
from passwords import DUMMY_HASH, hash_password, verify_password
from password_policy import password_policy_error
from common import security
from common.audit import audit
from common.secrets import read_secret

app = Flask(__name__)
# Install shared request validation and JWT authorization for Auth endpoints.
security.install(app, "auth")
USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
# Keep readiness false until the database schema has been initialized successfully.
READY = False
# Track authentication attempts per client address within a rolling time window.
WINDOW = 60
_attempts = defaultdict(deque)
_attempt_lock = threading.Lock()


def valid_credentials(username, password):
    # Apply the same username and password policy to registration, login, and CLI use.
    return (isinstance(username, str) and USERNAME.fullmatch(username)
            and password_policy_error(password, username) is None)


def issue_token(subject, roles, scope="catalog:read game:play"):
    # Sign a short-lived access token with Auth's private key and fixed issuer/audience.
    now = int(time.time())
    payload = {"iss": security.ISSUER, "aud": security.AUDIENCE, "sub": subject,
               "roles": roles, "scope": scope, "iat": now, "exp": now + 300, "jti": str(uuid.uuid4())}
    key = Path(os.environ.get("JWT_PRIVATE_KEY_FILE", "/run/secrets/jwt-private.pem")).read_bytes()
    return jwt.encode(payload, key, algorithm="RS256")


def provision(user):
    # Provision the player profile and initial collection through their owning services.
    # If provisioning fails, the account remains available for a later login retry.
    token = issue_token("auth", ["service:auth"])
    headers = {"Authorization": "Bearer " + token}
    ca = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
    player_id = user["player_id"]
    requests_to_send = [
        (os.environ.get("PLAYERS_URL", "https://players:5000") + "/internal/players",
         {"player_id": player_id, "display_name": user["display_name"]}),
        (os.environ.get("COLLECTION_URL", "https://us06-collection:5000") + f"/players/{player_id}/collection/initialize", None),
    ]
    for url, body in requests_to_send:
        response = requests.post(url, json=body, headers=headers, verify=ca, timeout=15)
        response.raise_for_status()


def rate_limit():
    # Enforce a bounded in-memory limit for HTTP authentication requests; the CLI bypasses it.
    now = time.monotonic()
    identity = request.remote_addr or "unknown"
    with _attempt_lock:
        if len(_attempts) >= 1024 and identity not in _attempts:
            stale = [key for key, values in _attempts.items() if not values or values[-1] < now - WINDOW]
            for key in stale:
                _attempts.pop(key, None)
            if len(_attempts) >= 1024:
                return True
        events = _attempts[identity]
        while events and events[0] <= now - WINDOW:
            events.popleft()
        if len(events) >= int(os.environ.get("AUTH_RATE_LIMIT", "60")):
            return True
        events.append(now)
    return False


@app.before_request
def throttle_credentials():
    # Apply throttling only to the public login and registration routes.
    if request.endpoint in {"login", "register"} and rate_limit():
        response = security.deny(429, "too_many_requests", "Retry authentication later")
        response.headers["Retry-After"] = "60"
        audit("login", "denied")
        return response
    return None


@app.errorhandler(mysql.connector.Error)
def unavailable(_error):
    # Avoid exposing database diagnostics to unauthenticated clients.
    return security.deny(503, "auth_unavailable", "Authentication is temporarily unavailable")


@app.get("/health")
def health():
    # Report starting until the service has completed database initialization.
    return jsonify(status="ok" if READY else "starting"), 200 if READY else 503


@app.post("/register")
def register():
    # Validate the registration payload and assign the player role on the server.
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) - {"username", "password", "display_name"} or not {"username", "password"} <= set(body):
        return security.deny(400, "invalid_request", "Expected username, password and optional display_name")
    username, password = body["username"], body["password"]
    name = body.get("display_name", username)
    if not isinstance(username, str) or not USERNAME.fullmatch(username):
        return security.deny(400, "invalid_request", "Username must contain 3-32 ASCII letters, digits, _, . or -.")
    # Validate the password before account creation; never persist the submitted plaintext value.
    policy_error = password_policy_error(password, username)
    if policy_error:
        return security.deny(400, "invalid_request", policy_error)
    if not isinstance(name, str) or not name.strip() or not 1 <= len(name) <= 80 or not name.isprintable():
        return security.deny(400, "invalid_request", "Display name must contain 1-80 printable characters.")
    player_id = str(uuid.uuid4())
    try:
        # Roles are server-assigned so a client cannot grant itself elevated privileges.
        db.create_user(player_id, username, hash_password(password), ["player"], name)
    except mysql.connector.IntegrityError:
        return security.deny(409, "registration_unavailable", "Registration cannot be completed with these credentials")
    audit("registration", "success", user=player_id)
    # Game provisioning runs during login; the client cannot declare provisioning successful.
    return jsonify(player_id=player_id, registered=True), 201


def invalid_client():
    # Return a standards-compliant Basic challenge for invalid service credentials.
    response = security.deny(401, "invalid_client", "Invalid client credentials")
    response.headers["WWW-Authenticate"] = 'Basic realm="monster-tamers-services"'
    return response


@app.post("/token")
def login():
    # Handle player password grants and service client-credentials grants.
    body = request.get_json(silent=True) if request.is_json else request.form.to_dict()
    if not isinstance(body, dict):
        return security.deny(400, "invalid_request", "Expected an OAuth2 form")
    grant = body.get("grant_type")
    if grant == "client_credentials":
        # Service identities are restricted to the explicitly configured internal callers.
        if set(body) - {"grant_type"}:
            return security.deny(400, "invalid_request", "Unsupported client parameters")
        credentials = request.authorization
        identity = credentials.username if credentials and credentials.type.lower() == "basic" else ""
        if identity not in {"us06", "us14"}:
            return invalid_client()
        import hmac
        expected = read_secret("CLIENT_" + identity.upper(), "/run/secrets/client-" + identity)
        if not hmac.compare_digest((credentials.password or "").encode(), expected.encode()):
            return invalid_client()
        token = issue_token(identity, ["service:" + identity], "service:" + identity)
        audit("service_login", "success", user=identity)
        return jsonify(access_token=token, token_type="Bearer", expires_in=300, scope="service:" + identity), 200
    if grant != "password":
        return security.deny(400, "unsupported_grant_type", "Use grant_type=password")
    if set(body) - {"grant_type", "username", "password", "scope"}:
        return security.deny(400, "invalid_request", "Unsupported token parameters")
    username, password = body.get("username"), body.get("password")
    # Check a dummy hash for unknown usernames to reduce account-enumeration timing differences.
    if not valid_credentials(username, password):
        return security.deny(400, "invalid_request", "Invalid credential format")
    user = db.get_user(username)
    valid = verify_password(password, user["password_hash"] if user else DUMMY_HASH)
    if not valid or user is None:
        audit("login", "denied")
        return security.deny(401, "invalid_grant", "Wrong username or password")
    allowed_scopes = {"catalog:read"} | ({"game:play"} if "player" in user["roles"] or "admin" in user["roles"] else set())
    scope = body.get("scope", "")
    if not isinstance(scope, str) or len(scope) > 200:
        return security.deny(400, "invalid_request", "scope must be a short string")
    requested = set(scope.split())
    if requested - allowed_scopes:
        return security.deny(400, "invalid_scope", "Requested scope is not allowed")
    try:
        # Ensure game resources exist before issuing a player token after registration or login.
        if "player" in user["roles"] or "admin" in user["roles"]:
            provision(user)
    except requests.RequestException:
        audit("login", "failure", user=user["player_id"])
        return security.deny(503, "game_unavailable", "Game initialization is temporarily unavailable; retry login")
    token = issue_token(user["player_id"], user["roles"], " ".join(sorted(requested or allowed_scopes)))
    audit("login", "success", user=user["player_id"])
    return jsonify(access_token=token, token_type="Bearer", expires_in=300,
                   scope=" ".join(sorted(requested or allowed_scopes)), player_id=user["player_id"]), 200


if __name__ == "__main__":
    # Initialize the Auth database before accepting HTTPS requests inside the Docker network.
    db.initialize()
    READY = True
    # Listen on the container network; only the API Gateway publishes a host port.
    app.run(host="0.0.0.0", port=5000,  # nosec B104
            ssl_context=(os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt"),
                         os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")))
