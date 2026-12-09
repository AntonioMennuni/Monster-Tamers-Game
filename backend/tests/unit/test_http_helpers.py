# Test individual request/response helpers without starting a server.
import pytest
import requests
from unit_support import HttpResponse


@pytest.mark.parametrize("folder, function", [("players","json_body"), ("us14","body_with")])
@pytest.mark.parametrize("body", [None, [], "text", {}, {"value":1, "extra":2}])
def test_json_body_requires_exactly_the_expected_fields(services, folder, function, body):
    # Provide request through a context and call only the validation function.
    module = services[folder].app
    with module.app.test_request_context("/", method="POST", json=body):
        with pytest.raises(module.Problem) as caught:
            getattr(module, function)(["value"])
    assert (caught.value.code, caught.value.status) == ("invalid_request", 400)


@pytest.mark.parametrize("folder, function", [("players","json_body"), ("us14","body_with")])
def test_json_body_accepts_exact_fields_in_any_order(services, folder, function):
    # Required fields must be present, but their order does not matter.
    module = services[folder].app
    body = {"second":2, "first":1}
    with module.app.test_request_context("/", method="POST", json=body):
        assert getattr(module, function)(["first", "second"]) == body


@pytest.mark.parametrize("folder, function", [("players","json_body"), ("us14","body_with")])
def test_malformed_json_is_a_validation_error(services, folder, function):
    # Unreadable JSON becomes invalid_request instead of being processed.
    module = services[folder].app
    with module.app.test_request_context("/", method="POST", data="{broken", content_type="application/json"):
        with pytest.raises(module.Problem) as caught:
            getattr(module, function)(["value"])
    assert caught.value.code == "invalid_request"


def test_collection_catalog_request_preserves_path_query_and_payload(services, monkeypatch):
    # Check the URL, filter, timeout, and content returned by the adapter function.
    module = services["us06"].app
    calls = []
    def get(*args, **kwargs):
        calls.append((args, kwargs))
        return HttpResponse({"items":[]})
    monkeypatch.setattr(module.requests, "get", get)
    assert module.catalog_request("/monsters", params={"rarity":"raro"}) == ({"items":[]}, None)
    assert calls == [((module.US10_URL + "/monsters",), {"params":{"rarity":"raro"}, "timeout":module.REQUEST_TIMEOUT, "verify":module.TLS_CA_BUNDLE, "headers":{}})]


@pytest.mark.parametrize("response", [HttpResponse({}, status=503), HttpResponse([]), HttpResponse(ValueError("JSON"))])
def test_collection_rejects_bad_catalog_responses(services, monkeypatch, response):
    # HTTP errors, invalid JSON, and non-object payloads become 502 responses.
    module = services["us06"].app
    monkeypatch.setattr(module.requests, "get", lambda *a, **kw: response)
    with module.app.app_context():
        payload, (error, status) = module.catalog_request("/monsters")
    assert payload is None
    assert status == 502
    assert error.get_json()["error"] == "catalog_unavailable"


@pytest.mark.parametrize("failure", [requests.Timeout(), requests.ConnectionError()])
def test_collection_maps_transport_errors_to_its_502_contract(services, monkeypatch, failure):
    # Collection maps timeouts to 502; the Gateway and Encounters use 504.
    module = services["us06"].app
    def unavailable(*args, **kwargs):
        raise failure
    monkeypatch.setattr(module.requests, "get", unavailable)
    with module.app.app_context():
        payload, (error, status) = module.catalog_request("/monsters")
    assert payload is None
    assert (error.get_json()["error"], status) == ("catalog_unavailable", 502)


def test_encounter_remote_forwards_the_real_contract(services, monkeypatch):
    # Each RPC must pass the correct method, destination, JSON body, and timeout.
    module = services["us14"].app
    calls = []
    def request(*args, **kwargs):
        calls.append((args, kwargs))
        return HttpResponse({"xp_after":150})
    monkeypatch.setattr(module.requests, "request", request)
    assert module.remote("players", "POST", "/xp", {"xp_earned":50}) == {"xp_after":150}
    assert calls == [(("POST", module.URLS["players"] + "/xp"), {"json":{"xp_earned":50}, "timeout":module.TIMEOUT, "verify":module.TLS_CA_BUNDLE, "headers":{}})]


@pytest.mark.parametrize("status, expected", [(400,400), (404,404), (409,409), (401,502), (500,502), (503,502)])
def test_encounter_remote_preserves_domain_errors_and_maps_other_failures(services, monkeypatch, status, expected):
    # Preserve the application meaning of 400/404/409; map other errors to 502.
    module = services["us14"].app
    monkeypatch.setattr(module.requests, "request", lambda *a, **kw: HttpResponse({"error":"upstream_code", "message":"reason"}, status=status))
    with pytest.raises(module.Problem) as caught:
        module.remote("players", "GET", "/profile")
    assert (caught.value.code, caught.value.message, caught.value.status) == ("upstream_code", "reason", expected)


def test_encounter_remote_supplies_missing_error_details(services, monkeypatch):
    # Encounters returns a recognizable error when the dependency omits details.
    module = services["us14"].app
    monkeypatch.setattr(module.requests, "request", lambda *a, **kw: HttpResponse({}, status=503))
    with pytest.raises(module.Problem) as caught:
        module.remote("players", "GET", "/profile")
    assert (caught.value.code, caught.value.status) == ("upstream_error", 502)


@pytest.mark.parametrize("payload", [[], "text", None, ValueError("broken JSON")])
def test_encounter_remote_requires_an_object_json(services, monkeypatch, payload):
    # Do not use a response as a result unless it contains a JSON object.
    module = services["us14"].app
    monkeypatch.setattr(module.requests, "request", lambda *a, **kw: HttpResponse(payload))
    with pytest.raises(module.Problem) as caught:
        module.remote("catalog", "GET", "/monsters")
    assert (caught.value.code, caught.value.status) == ("upstream_unavailable", 502)


@pytest.mark.parametrize("failure, code, status", [(requests.Timeout(),"upstream_timeout",504), (requests.ConnectionError(),"upstream_unavailable",502)])
def test_encounter_remote_distinguishes_timeout_from_connection_failure(services, monkeypatch, failure, code, status):
    # A timeout produces 504; a failed connection produces 502.
    module = services["us14"].app
    def unavailable(*args, **kwargs):
        raise failure
    monkeypatch.setattr(module.requests, "request", unavailable)
    with pytest.raises(module.Problem) as caught:
        module.remote("catalog", "GET", "/monsters")
    assert (caught.value.code, caught.value.status) == (code, status)
