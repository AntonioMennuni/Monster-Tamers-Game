# Exposes the public REST API, validates bearer tokens, and forwards requests to internal services.
import os

# Flask builds the HTTP API; jsonify creates JSON responses and request
# provides access to the incoming HTTP request and its JSON body.
import requests
from flask import Flask, Response, jsonify, request, has_request_context

# Create the Flask application. The @app.get and @app.post decorators below
# register the available HTTP endpoints on this application.
from common import security, crypto

app = Flask(__name__)
security.install(app, "gateway")

# Internal addresses of the microservices. In Docker Compose these variables
# are set to service DNS names and their internal port 5000.
# The localhost addresses are fallback values for running locally outside
# Compose; inside a container, localhost refers to that same container.
US06_URL = os.environ.get("US06_URL", "https://localhost:5001").rstrip("/")
US10_URL = os.environ.get("US10_URL", "https://localhost:5002").rstrip("/")
US14_URL = os.environ.get("US14_URL", "https://us14-encounters:5000").rstrip("/")
PLAYERS_URL = os.environ.get("PLAYERS_URL", "https://players:5000").rstrip("/")
TLS_CA_BUNDLE = os.environ.get("TLS_CA_BUNDLE", "/run/secrets/ca-bundle.pem")
TLS_CERT_FILE = os.environ.get("TLS_CERT_FILE", "/run/secrets/server.crt")
TLS_KEY_FILE = os.environ.get("TLS_KEY_FILE", "/run/secrets/server.key")

# Maximum time, in seconds, that a synchronous Gateway call waits for
# a microservice response.
REQUEST_TIMEOUT = float(os.environ.get("REQUEST_TIMEOUT_SECONDS", "5"))

# Local web origins allowed to call the Gateway from a browser.
# An origin consists of a scheme, host, and port; omitted ports here
# correspond to the default HTTP port (80).
ALLOWED_ORIGINS = {
    "https://localhost",
    "https://127.0.0.1",
    "https://localhost:8080",
    "https://127.0.0.1:8080",
}


def gateway_error(code, message, status):
    # Build an HTTP JSON error response and its status code.
    # Flask accepts the (body, status) pair as a route's return value.
    return jsonify(error=code, message=message), status


def forward(method, url, *, params=None, json_body=None):
    # Synchronously forward an HTTP request to a microservice.
    # method and url define the method and address; params adds query-string
    # parameters (?key=value); json_body is the optional JSON request body.
    # The calling function waits until the service responds or
    # REQUEST_TIMEOUT expires.
    try:
        upstream = requests.request(
            method,
            url,
            params=params,
            json=json_body,
            headers={"Authorization": request.headers.get("Authorization", "")} if has_request_context() else {},
            timeout=REQUEST_TIMEOUT,
            verify=TLS_CA_BUNDLE,
        )

        # Build a Gateway HTTP response using the body, status code,
        # and Content-Type received from the microservice. Other upstream response
        # headers are not copied.
        content_type = upstream.headers.get("Content-Type", "application/json")
        response = Response(upstream.content, status=upstream.status_code, content_type=content_type)
        for header in ("WWW-Authenticate", "Retry-After"):
            if header in upstream.headers:
                response.headers[header] = upstream.headers[header]
        return response
    except requests.Timeout:
        # 504 Gateway Timeout: the microservice did not respond in time.
        return gateway_error("upstream_timeout", "An internal service did not respond in time", 504)
    except requests.RequestException:
        # 502 Bad Gateway: a network error or another upstream-call failure occurred.
        app.logger.exception("Internal service request failed: %s", url)
        return gateway_error("upstream_error", "An internal service request failed", 502)


# Flask automatically calls this after a route has produced a response.
# Add the CORS headers needed by the browser, only for allowed origins.
# CORS governs cross-origin browser requests; it does not authenticate users.
@app.after_request
def add_development_cors(response):
    # Origin is the origin of the web page that generated the request.
    origin = request.headers.get("Origin")
    if origin in ALLOWED_ORIGINS:
        response.headers["Access-Control-Allow-Origin"] = origin
        # Indicate that CORS rules vary according to the request origin.
        response.headers["Vary"] = "Origin"
        # HTTP methods and headers allowed for browser requests.
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    # Flask sends the response returned by this to the client.
    return response


# Flask calls this before executing the function associated with a route.
# Browsers can send OPTIONS as a CORS preflight to check in advance
# whether a cross-origin request is allowed.
@app.before_request
def handle_preflight():
    if request.method == "OPTIONS":
        # Empty response body. Returning from before_request stops route processing
        # here; the response still passes through the after_request hook.
        return Response(status=204)
    # For other methods this function returns no response, so Flask continues
    # by calling the matching route function.


# Health-check endpoint used, for example, by the Docker Compose healthcheck.
# GET /health -> JSON {"status": "ok"} with HTTP status 200.
@app.get("/health")
def health():
    return jsonify(status="ok"), 200


# Public Gateway endpoint for reading the catalog.
# This decorator maps a GET request to this path to the function below.
# request.args contains optional query parameters, for example ?rarity=epic;
# it is empty when none are provided. Any values are forwarded to US-10.
@app.get("/api/v1/catalog/monsters")
def list_catalog():
    return forward("GET", f"{US10_URL}/monsters", params=request.args)


# <monster_id> is a dynamic path parameter. For example, in the request
# /api/v1/catalog/monsters/braciacoda Flask passes "braciacoda" to the function.
# This public route maps to US-10's internal GET /monsters/<id> endpoint;
# the two paths do not have to be identical.
@app.get("/api/v1/catalog/monsters/<monster_id>")
def monster_details(monster_id):
    return forward("GET", f"{US10_URL}/monsters/{monster_id}")


# Return the monster image. The ID is captured from the path;
# forward preserves the upstream Content-Type, for example image/svg+xml.
@app.get("/api/v1/catalog/monsters/<monster_id>/image")
def monster_image(monster_id):
    return forward("GET", f"{US10_URL}/monsters/{monster_id}/image")

# Read the collection associated with player_id and forward the GET to US-06.
# This route also currently uses the ID received from the client in the path;
# player login, sessions, and authorization are not implemented here yet.
@app.get("/api/v1/players/<player_id>/collection")
def get_collection(player_id):
    return forward("GET", f"{US06_URL}/players/{player_id}/collection")


@app.get("/api/v1/players/<player_id>")
def player_profile(player_id):
    return forward("GET", f"{PLAYERS_URL}/players/{player_id}")


@app.get("/api/v1/encounter-options")
def encounter_options():
    return forward("GET", f"{US14_URL}/encounter-options")


@app.route("/api/v1/players/<player_id>/team", methods=["GET", "PUT"])
def player_team(player_id):
    return forward(request.method, f"{US14_URL}/players/{player_id}/team",
                   json_body=request.get_json(silent=True) if request.method == "PUT" else None)


@app.route("/api/v1/players/<player_id>/encounters", methods=["GET", "POST"])
def player_encounters(player_id):
    return forward(request.method, f"{US14_URL}/players/{player_id}/encounters", params=request.args,
                   json_body=request.get_json(silent=True) if request.method == "POST" else None)


@app.get("/api/v1/players/<player_id>/encounters/current")
def current_encounter(player_id):
    return forward("GET", f"{US14_URL}/players/{player_id}/encounters/current")


@app.get("/api/v1/players/<player_id>/encounters/<encounter_id>")
def encounter_details(player_id, encounter_id):
    return forward("GET", f"{US14_URL}/players/{player_id}/encounters/{encounter_id}")


@app.post("/api/v1/players/<player_id>/encounters/<encounter_id>/resolve")
def resume_encounter(player_id, encounter_id):
    return forward("POST", f"{US14_URL}/players/{player_id}/encounters/{encounter_id}/resolve",
                   json_body=request.get_json(silent=True))


# Start Flask's development server when this file is run directly.
# host=0.0.0.0 allows the process to receive connections from outside the
# container over the Docker network; port=8000 is the Gateway's internal port.
# Docker Compose then publishes this port on the host computer.

AUTH_URL = os.environ.get("AUTH_URL", "https://auth:5000").rstrip("/")


@app.post("/token")
def login():
    # The password grant uses this single endpoint; do not log the body.
    try:
        upstream = requests.post(AUTH_URL + "/token", data=request.get_data(),
            headers={"Content-Type": request.content_type or "application/x-www-form-urlencoded",
                     "Authorization": request.headers.get("Authorization", "")},
            timeout=REQUEST_TIMEOUT, verify=TLS_CA_BUNDLE)
        response = Response(upstream.content, status=upstream.status_code, content_type="application/json")
        for header in ("WWW-Authenticate", "Retry-After"):
            if header in upstream.headers:
                response.headers[header] = upstream.headers[header]
        return response
    except requests.RequestException:
        return gateway_error("auth_unavailable", "Authentication is temporarily unavailable", 503)


@app.post("/register")
def register():
    try:
        upstream = requests.post(AUTH_URL + "/register", json=request.get_json(silent=True),
                                 timeout=REQUEST_TIMEOUT, verify=TLS_CA_BUNDLE)
        response = Response(upstream.content, status=upstream.status_code, content_type="application/json")
        if "Retry-After" in upstream.headers:
            response.headers["Retry-After"] = upstream.headers["Retry-After"]
        return response
    except requests.RequestException:
        return gateway_error("auth_unavailable", "Authentication is temporarily unavailable", 503)


@app.get("/api/v1/me")
def current_user():
    from flask import g
    return jsonify(player_id=g.claims["sub"], roles=g.claims["roles"]), 200


if __name__ == "__main__":
    # Listen on the container's internal interfaces; only the Gateway publishes a port.
    app.run(host="0.0.0.0", port=8000, ssl_context=(TLS_CERT_FILE, TLS_KEY_FILE))  # nosec B104

