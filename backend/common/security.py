# Shared request validation, JWT verification, authorization policy, and service-token handling.
import json
import math
import logging
import os
import re
import threading
import time
from functools import lru_cache
from pathlib import Path

import jwt
import requests
from flask import g, jsonify, request
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import BadRequest

from common.audit import audit
from common.crypto import CorruptData
from common.secrets import read_secret

ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
ISSUER = "monster-tamers-auth"
AUDIENCE = "monster-tamers-api"

# Central role policy. The admin role is assigned only through the Auth CLI.
# service:* roles are issued exclusively through the client_credentials grant.
POLICY = {
    "gateway": {
        "list_catalog": {"player", "viewer"}, "monster_details": {"player", "viewer"},
        "monster_image": {"player", "viewer"},
        "get_collection": {"player"}, "player_profile": {"player"},
        "encounter_options": {"player"}, "player_team": {"player"},
        "player_encounters": {"player"}, "current_encounter": {"player"},
        "encounter_details": {"player"}, "resume_encounter": {"player"},
        "current_user": {"player", "viewer"},
    },
    "us10": {
        "list_monsters": {"player", "viewer", "service:us06", "service:us14"},
        "get_monster": {"player", "viewer", "service:us06", "service:us14"},
        "get_monster_image": {"player", "viewer", "service:us06", "service:us14"},
    },
    "us06": {
        "initialize_collection": {"service:auth"},
        "view_collection": {"player", "service:us14"},
        "add_reward_monster": {"service:us14"}, "upgrade_monster": {"service:us14"},
        "upgrade_batch": {"service:us14"},
    },
    "players": {
        "create_profile": {"service:auth"},
        "profile": {"player", "service:us14"},
        "award_xp": {"service:us14"},
    },
    "us14": {name: {"player"} for name in (
        "encounter_options", "team", "start_encounter", "history",
        "current_encounter", "encounter_details")},
}


def _reject_constant(_value):
    raise ValueError("Non-finite JSON number")


def _float(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite JSON number")
    return result


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


class StrictJSON(DefaultJSONProvider):
    def loads(self, value, **kwargs):
        return json.loads(value, parse_constant=_reject_constant,
                          parse_float=_float, object_pairs_hook=_object, **kwargs)


def _validate(value, depth=0):
    if depth > 8:
        raise ValueError("JSON nesting is too deep")
    if isinstance(value, str):
        if len(value) > 1000 or (value and not value.isprintable()):
            raise ValueError("Text contains unsupported characters or is too long")
    elif isinstance(value, dict):
        if len(value) > 50:
            raise ValueError("Too many fields")
        for key, item in value.items():
            _validate(key, depth + 1)
            _validate(item, depth + 1)
    elif isinstance(value, list):
        if len(value) > 100:
            raise ValueError("Too many items")
        for item in value:
            _validate(item, depth + 1)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value) or abs(value) > 10**15:
            raise ValueError("Number outside supported range")


@lru_cache(maxsize=4)
def _public_key(path):
    return Path(path).read_bytes()


def decode_token(token):
    # Verify the signature and claims locally; no Auth or token-introspection call is needed.
    if not isinstance(token, str) or len(token) > 8192:
        raise jwt.InvalidTokenError("Invalid token length")
    claims = jwt.decode(token, _public_key(os.environ.get("JWT_PUBLIC_KEY_FILE", "/run/secrets/jwt-public.pem")),
                        algorithms=["RS256"], audience=AUDIENCE, issuer=ISSUER,
                        options={"require": ["exp", "iss", "aud", "sub", "iat", "roles", "scope"]})
    if (not ID.fullmatch(claims["sub"]) or not isinstance(claims["roles"], list)
            or not claims["roles"] or any(not isinstance(role, str) for role in claims["roles"])
            or type(claims["exp"]) is not int or type(claims["iat"]) is not int
            or not isinstance(claims["scope"], str)
            or claims["exp"] <= claims["iat"]):
        raise jwt.InvalidTokenError("Invalid claims")
    return claims


def deny(status, code, message):
    response = jsonify(error=code, message=message)
    response.status_code = status
    if status == 401:
        response.headers["WWW-Authenticate"] = 'Bearer realm="monster-tamers"'
    return response


def authenticate():
    # Accept a bearer header and expose only a locally verified identity to the request.
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token or " " in token:
        return None, deny(401, "unauthorized", "A valid bearer token is required")
    try:
        claims = decode_token(token)
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None, deny(401, "unauthorized", "A valid bearer token is required")
    g.user = claims["sub"]
    g.claims = claims
    return claims, None


def install(app, service):
    # Install the same boundary checks in every service application.
    # Suppress default HTTP access logs so query strings and hostile URLs are not retained.
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    app.json = StrictJSON(app)
    app.config["MAX_CONTENT_LENGTH"] = 16384
    app.config["MAX_FORM_MEMORY_SIZE"] = 16384
    app.config["MAX_FORM_PARTS"] = 10

    @app.before_request
    def protect_boundary():
        if request.path == "/health" or request.method == "OPTIONS":
            return None
        if service == "auth":
            # Auth validates OAuth grants and credentials in its public route handlers.
            pass
        elif service == "gateway" and request.endpoint in {"login", "register"}:
            pass
        elif request.endpoint is not None:
            claims, failure = authenticate()
            if failure is not None:
                return failure
            allowed = POLICY.get(service, {}).get(request.endpoint, set())
            roles = set(claims["roles"])
            if not allowed.intersection(roles) and "admin" not in roles:
                return deny(403, "forbidden", "This role cannot perform this operation")
            if roles.intersection({"player", "viewer", "admin"}):
                required_scope = "catalog:read" if request.endpoint in {
                    "list_catalog", "monster_details", "monster_image", "list_monsters",
                    "get_monster", "get_monster_image"} else "game:play"
                if request.endpoint != "current_user" and required_scope not in claims["scope"].split():
                    return deny(403, "insufficient_scope", "Token scope does not allow this operation")
            player_id = (request.view_args or {}).get("player_id")
            # A player may address only their own ID, taken from the verified token.
            if player_id and ID.fullmatch(player_id) and roles.intersection({"player", "viewer"}):
                if player_id != claims["sub"] and "admin" not in roles:
                    return deny(403, "forbidden", "This resource belongs to another player")
        try:
            for name, value in (request.view_args or {}).items():
                _validate(value)
                pattern = r"[a-z0-9-]{1,100}" if name == "monster_id" else r"[A-Za-z0-9_-]{1,80}"
                if not re.fullmatch(pattern, value):
                    # Preserve the public error codes already defined by the game API contracts.
                    encounter_routes = {"player_team", "player_encounters", "current_encounter", "encounter_details", "resume_encounter"}
                    code = "invalid_id" if service == "us14" or (service == "gateway" and request.endpoint in encounter_routes) else (
                        "invalid_player_id" if name == "player_id" else "invalid_request")
                    return deny(400, code, "Invalid resource identifier")
            if len(request.query_string) > 2048:
                raise ValueError("Query is too long")
            allowed_query = {"rarity"} if request.endpoint in {"list_monsters", "list_catalog"} else (
                {"limit", "offset"} if request.endpoint in {"history", "player_encounters"} else set())
            for key in request.args:
                if key not in allowed_query or len(request.args.getlist(key)) != 1:
                    raise ValueError("Unsupported or repeated query parameter")
                _validate(request.args[key])
            if request.content_length or request.headers.get("Transfer-Encoding"):
                # Preserve the body bytes so the Gateway can forward the OAuth2 form unchanged.
                request.get_data(cache=True)
                if request.method in {"GET", "HEAD", "DELETE"}:
                    raise ValueError("This operation does not accept a body")
                if request.is_json:
                    _validate(request.get_json())
                elif service in {"auth", "gateway"} and request.endpoint == "login" and request.mimetype == "application/x-www-form-urlencoded":
                    for key in request.form:
                        if len(request.form.getlist(key)) != 1:
                            raise ValueError("Repeated form parameter")
                        _validate(request.form[key])
                else:
                    raise ValueError("Expected JSON or an OAuth2 form")
        except (ValueError, BadRequest, OverflowError):
            return deny(400, "invalid_request", "Input does not match the supported format or limits")
        return None

    @app.errorhandler(413)
    def too_large(_error):
        return deny(413, "payload_too_large", "Request body exceeds 16384 bytes")

    @app.errorhandler(CorruptData)
    def unreadable(_error):
        return deny(503, "protected_data_unavailable", "Protected data is temporarily unavailable")

    @app.after_request
    def response_security(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path != "/health" and "image" not in (request.endpoint or ""):
            response.headers["Cache-Control"] = "no-store"
        if service == "gateway" and request.path != "/health" and request.method != "OPTIONS":
            status = response.status_code
            audit("request", "success" if status < 400 else "denied" if status in {401, 403, 429} else "failure",
                  user=g.get("user", "-"), method=request.method,
                  route=str(request.url_rule) if request.url_rule else "unknown", status=status)
        return response


_service_token = None
_service_expiry = 0
_service_lock = threading.Lock()


def service_headers():
    # Reuse a service JWT and contact Auth only when the cached token needs renewal.
    offline = os.environ.get("SERVICE_TOKEN_FILE")
    if offline:
        # Component tests use an offline-signed token and do not start Auth or an Auth stub.
        token = read_secret("SERVICE_TOKEN", offline)
        decode_token(token)
        return {"Authorization": "Bearer " + token}
    global _service_token, _service_expiry
    with _service_lock:
        if _service_token is None or time.time() >= _service_expiry - 15:
            response = requests.post(os.environ.get("AUTH_URL", "https://auth:5000") + "/token",
                data={"grant_type": "client_credentials"},
                auth=(os.environ["SERVICE_CLIENT_ID"], read_secret("SERVICE_CLIENT_SECRET", "/run/secrets/client-secret")),
                timeout=5, verify=os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem"))
            response.raise_for_status()
            payload = response.json()
            _service_token = payload["access_token"]
            claims = decode_token(_service_token)
            _service_expiry = claims["exp"]
        return {"Authorization": "Bearer " + _service_token}
