# Gateway forwarding, errors, and destination selection with in-memory HTTP substitutes.
import pytest
import requests

from unit_support import HttpResponse


@pytest.mark.parametrize("status, content_type, content", [(200,"application/json", b'{"ok":true}'), (201,"application/json",b'{}'), (400,"application/json",b'{"error":"invalid"}'), (404,"text/plain",b'missing'), (200,"image/svg+xml",b'<svg/>'), (200,"image/jpeg",b"\xff\xd8\xff\xe0\x00\x10\xff\xd9")])
def test_forward_preserves_body_status_and_content_type(services, monkeypatch, status, content_type, content):
    # Forward the method and data and preserve the service response, including errors, SVG, or JPEG bytes.
    module = services["gateway"].app
    calls = []
    def request(*args, **kwargs):
        calls.append((args, kwargs))
        return HttpResponse(status=status, content=content, headers={"Content-Type":content_type})
    monkeypatch.setattr(module.requests, "request", request)
    with module.app.app_context():
        response = module.forward("POST", "https://service/action", params={"a":"b"}, json_body={"value":3})
    assert response.status_code == status
    assert response.data == content
    assert response.headers["Content-Type"] == content_type
    assert calls == [(("POST", "https://service/action"), {"params":{"a":"b"}, "json":{"value":3}, "headers":{}, "timeout":module.REQUEST_TIMEOUT, "verify":module.TLS_CA_BUNDLE})]


def test_forward_supplies_a_default_content_type(services, monkeypatch):
    # Without a Content-Type from the dependency, the Gateway uses application/json.
    module = services["gateway"].app
    monkeypatch.setattr(module.requests, "request", lambda *a, **kw: HttpResponse())
    with module.app.app_context():
        response = module.forward("GET", "https://service")
    assert response.headers["Content-Type"] == "application/json"


@pytest.mark.parametrize("failure, code, status", [(requests.Timeout(),"upstream_timeout",504), (requests.ConnectionError(),"upstream_error",502)])
def test_forward_translates_transport_failures(services, monkeypatch, failure, code, status):
    # Distinguish a 504 timeout from a 502 connection error without a real network.
    module = services["gateway"].app
    def unavailable(*args, **kwargs):
        raise failure
    monkeypatch.setattr(module.requests, "request", unavailable)
    with module.app.app_context():
        response, actual_status = module.forward("GET", "https://service")
    assert actual_status == status
    assert response.get_json()["error"] == code


# Call the routing functions directly. The Flask context provides the method,
# JSON, and query string; forward is replaced, so no request is sent.
@pytest.mark.parametrize("function, arguments, method, target", [
    ("list_catalog",(),"GET","catalog/monsters"),
    ("monster_details",("a",),"GET","catalog/monsters/a"),
    ("monster_image",("a",),"GET","catalog/monsters/a/image"),
    ("get_collection",("p",),"GET","collection/players/p/collection"),
    ("player_profile",("p",),"GET","players/players/p"),
    ("encounter_options",(),"GET","encounters/encounter-options"),
    ("player_team",("p",),"GET","encounters/players/p/team"),
    ("player_team",("p",),"PUT","encounters/players/p/team"),
    ("player_encounters",("p",),"GET","encounters/players/p/encounters"),
    ("player_encounters",("p",),"POST","encounters/players/p/encounters"),
    ("current_encounter",("p",),"GET","encounters/players/p/encounters/current"),
    ("encounter_details",("p","e"),"GET","encounters/players/p/encounters/e"),
    ("resume_encounter",("p","e"),"POST","encounters/players/p/encounters/e/resolve"),
])
def test_routing_uses_the_right_service_method_and_data(services, monkeypatch, function, arguments, method, target):
    # Check the destination, method, and data passed to forward for each function.
    module = services["gateway"].app
    for name, key in (("US10_URL","catalog"), ("US06_URL","collection"), ("US14_URL","encounters"), ("PLAYERS_URL","players")):
        monkeypatch.setattr(module, name, "https://" + key)
    calls = []
    sentinel = object()
    def forward(*args, **kwargs):
        calls.append((args, kwargs))
        return sentinel
    monkeypatch.setattr(module, "forward", forward)
    body = {"monster_ids":["a"]} if method == "PUT" else {"request_id":"one"} if function == "player_encounters" and method == "POST" else {}
    with module.app.test_request_context("/test?rarity=raro&limit=2&offset=1", method=method, json=body):
        assert getattr(module, function)(*arguments) is sentinel
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args == (method, "https://" + target)
    if function in ("list_catalog", "player_encounters"):
        assert dict(kwargs["params"]) == {"rarity":"raro", "limit":"2", "offset":"1"}
    if function in ("player_team", "player_encounters", "resume_encounter"):
        assert kwargs["json_body"] == (body if method in ("PUT", "POST") else None)


@pytest.mark.parametrize("origin, expected", [("https://localhost:8080",True), ("https://127.0.0.1:8080",True), ("https://another-site",False), ("http://localhost:8080",False)])
def test_browser_response_headers_follow_configured_origins(services, origin, expected):
    # Check the headers needed by the local frontend without opening a browser.
    from flask import Response
    module = services["gateway"].app
    with module.app.test_request_context("/", headers={"Origin":origin}):
        response = module.add_development_cors(Response("ok"))
    assert ("Access-Control-Allow-Origin" in response.headers) is expected
    if expected:
        assert response.headers["Access-Control-Allow-Origin"] == origin
        assert "Content-Type" in response.headers["Access-Control-Allow-Headers"]


@pytest.mark.parametrize("method, expected", [("OPTIONS",204), ("GET",None)])
def test_preflight_is_local_and_regular_requests_continue(services, method, expected):
    # OPTIONS returns 204; other methods continue to the requested function.
    module = services["gateway"].app
    with module.app.test_request_context("/", method=method):
        response = module.handle_preflight()
    assert (response.status_code if response is not None else None) == expected


def test_oauth_form_is_forwarded_after_boundary_validation(services, monkeypatch):
    # Reading the form for validation must not empty the body forwarded to Auth.
    module = services["gateway"].app
    calls = []
    def post(url, **kwargs):
        calls.append(kwargs)
        return HttpResponse(content=b'{"access_token":"unit-token"}', status=200)
    monkeypatch.setattr(module.requests, "post", post)
    response = module.app.test_client().post("/token", data={"grant_type":"password", "username":"alice", "password":"only-a-unit-password"})
    assert response.status_code == 200
    assert b"grant_type=password" in calls[0]["data"]
    assert calls[0]["headers"]["Content-Type"].startswith("application/x-www-form-urlencoded")


@pytest.mark.parametrize("path", ["/token", "/register"])
def test_gateway_preserves_authentication_retry_after(services, monkeypatch, path):
    # The client must receive the retry delay specified by Auth after too many attempts.
    module = services["gateway"].app
    upstream = HttpResponse(status=429, content=b'{"error":"too_many_requests"}',
                            headers={"Retry-After":"60"})
    monkeypatch.setattr(module.requests, "post", lambda *args, **kwargs: upstream)
    response = module.app.test_client().post(path, json={"username":"alice", "password":"only-a-unit-password"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
