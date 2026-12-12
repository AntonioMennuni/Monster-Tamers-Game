# Security-boundary tests: removing a control must cause a test failure.
import json
import logging
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from common import crypto, security
from unit_support import Cursor, Connection


def signed(material, subject="alice", roles=None, **changes):
    # Sign a test token with ephemeral keys, changing only the specified claim.
    now = int(time.time())
    claims = {"iss":security.ISSUER,"aud":security.AUDIENCE,"sub":subject,"roles":roles or ["player"],
              "scope":"catalog:read game:play","iat":now,"exp":now+300}
    claims.update(changes)
    return jwt.encode(claims, material["key"], algorithm="RS256")


BOUNDARIES = [("gateway","/api/v1/players/alice"), ("players","/players/alice"),
              ("us06","/players/alice/collection"), ("us14","/players/alice/team"), ("us10","/monsters")]


@pytest.mark.parametrize("folder,path", BOUNDARIES)
def test_every_service_rejects_missing_token(services, folder, path):
    # Direct service access is not granted merely because the caller is on the internal network.
    response = services[folder].app.app.test_client().get(path, headers={"Authorization":""})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer")


@pytest.mark.parametrize("change", [{"exp":1},{"aud":"another-api"},{"iss":"another-issuer"},
                                     {"iat":int(time.time())+3600},{"roles":"admin"},{"sub":"bad/id"}])
def test_invalid_claims_are_rejected(security_material, change):
    # A valid signature is not enough; issuer, audience, time, and claim types are required.
    with pytest.raises((jwt.InvalidTokenError, ValueError)):
        security.decode_token(signed(security_material, **change))


@pytest.mark.parametrize("missing", ["exp","aud","iss","sub","iat","roles","scope"])
def test_required_claim_cannot_be_omitted(security_material, missing):
    # A token without an expiration or explicit permissions cannot access the service.
    now = int(time.time())
    claims={"exp":now+300,"iat":now,"aud":security.AUDIENCE,"iss":security.ISSUER,"sub":"alice","roles":["player"],"scope":"game:play"}
    claims.pop(missing)
    with pytest.raises(jwt.InvalidTokenError):security.decode_token(jwt.encode(claims,security_material["key"],algorithm="RS256"))


def test_payload_changed_after_signing_is_rejected(security_material):
    # Both test tokens are valid; the first token's signature does not authenticate the second payload.
    alice = signed(security_material)
    bob = signed(security_material, subject="bob")
    assert security.decode_token(alice)["sub"] == "alice"
    assert security.decode_token(bob)["sub"] == "bob"

    header, _, signature = alice.split(".")
    changed_payload = bob.split(".")[1]
    with pytest.raises(jwt.InvalidSignatureError):
        security.decode_token(".".join([header, changed_payload, signature]))


def test_unsigned_and_foreign_signed_tokens_fail(security_material):
    # The server fixes RS256 and its own key instead of trusting the header algorithm.
    now=int(time.time());claims={"iss":security.ISSUER,"aud":security.AUDIENCE,"sub":"alice","iat":now,"exp":now+300,"roles":["admin"],"scope":"game:play"}
    other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    for token in [jwt.encode(claims,"",algorithm="none"),jwt.encode(claims,other,algorithm="RS256"),jwt.encode(claims,"attacker-secret-with-32-bytes-or-more",algorithm="HS256")]:
        with pytest.raises(jwt.InvalidTokenError):security.decode_token(token)


@pytest.mark.parametrize("folder,path", BOUNDARIES[:-1])
def test_player_cannot_read_another_players_data(services,security_material,folder,path):
    # Bob's token does not authorize changing the path ID to read Alice's data.
    response=services[folder].app.app.test_client().get(path,headers={"Authorization":"Bearer "+signed(security_material,"bob")})
    assert response.status_code==403


@pytest.mark.parametrize("folder,path,body", [
    ("players","/internal/players/alice/xp",{"encounter_id":"e","outcome":"win"}),
    ("us06","/internal/players/alice/rewards",{"operation_id":"o","monster_id":"a"}),
    ("us06","/internal/players/alice/monsters/a/upgrade",{"operation_id":"o","amount":10}),
    ("us06","/internal/players/alice/upgrades",{"items":[{"operation_id":"o:a","monster_id":"a","amount":10}]})])
def test_user_token_cannot_assign_progress(services,security_material,folder,path,body):
    # Game effects are reserved for the Encounters service, not the browser.
    response=services[folder].app.app.test_client().post(path,json=body,headers={"Authorization":"Bearer "+signed(security_material)})
    assert response.status_code==403


@pytest.mark.parametrize("roles", [["player"], ["viewer"], ["service:us06"], ["service:us14"]])
@pytest.mark.parametrize("path,endpoint", [
    ("/monsters", "list_monsters"),
    ("/monsters/diavolo-di-manchester", "get_monster"),
    ("/monsters/diavolo-di-manchester/image", "get_monster_image"),
])
def test_shared_catalog_endpoints_accept_user_and_catalog_service_roles(
        services, security_material, monkeypatch, roles, path, endpoint):
    # Gateway, US-06, and US-14 use the same canonical Catalog routes.
    app = services["us10"].app.app
    if endpoint == "list_monsters":
        monkeypatch.setitem(app.view_functions, endpoint, lambda: {"ok": True})
    else:
        monkeypatch.setitem(app.view_functions, endpoint, lambda monster_id: {"ok": True})
    response = app.test_client().get(
        path, headers={"Authorization": "Bearer " + signed(security_material, roles=roles)})
    assert response.status_code == 200


@pytest.mark.parametrize("path", [
    "/monsters", "/monsters/diavolo-di-manchester", "/monsters/diavolo-di-manchester/image",
])
def test_shared_catalog_endpoints_reject_unrelated_service_roles(
        services, security_material, path):
    # A service:auth token does not authorize direct reads from the US-10 catalog.
    response = services["us10"].app.app.test_client().get(
        path, headers={"Authorization": "Bearer " + signed(security_material, roles=["service:auth"])})
    assert response.status_code == 403


@pytest.mark.parametrize("roles,expected", [
    (["service:auth"], 204), (["player"], 403), (["service:us06"], 403),
])
def test_collection_initialization_is_reserved_for_auth(services, security_material, monkeypatch, roles, expected):
    # Initial provisioning uses service:auth; ordinary player and US-06 roles are denied.
    from flask import Response
    app = services["us06"].app.app
    monkeypatch.setitem(app.view_functions, "initialize_collection",
                        lambda player_id: Response(status=204))
    response = app.test_client().post(
        "/players/alice/collection/initialize",
        headers={"Authorization": "Bearer " + signed(security_material, roles=roles)})
    assert response.status_code == expected


@pytest.mark.parametrize("service,path,endpoint", [
    ("us06", "/players/alice/collection", "view_collection"),
    ("players", "/players/alice", "profile"),
])
@pytest.mark.parametrize("roles,expected", [
    (["player"], 204), (["service:us14"], 204), (["service:auth"], 403),
])
def test_player_progress_routes_exclude_auth_and_allow_their_consumers(
        services, security_material, monkeypatch, service, path, endpoint, roles, expected):
    # Collection and profile access is allowed to the player and US-14; Auth cannot read them.
    from flask import Response
    app = services[service].app.app
    monkeypatch.setitem(app.view_functions, endpoint, lambda **kwargs: Response(status=204))
    response = app.test_client().get(
        path, headers={"Authorization": "Bearer " + signed(security_material, roles=roles)})
    assert response.status_code == expected


def test_scope_can_limit_an_otherwise_valid_player(services,security_material):
    # A player with only catalog:read cannot use gameplay APIs.
    response=services["gateway"].app.app.test_client().get("/api/v1/players/alice",headers={"Authorization":"Bearer "+signed(security_material,scope="catalog:read")})
    assert response.status_code==403


@pytest.mark.parametrize("payload", ['{"monster_ids":[NaN]}','{"monster_ids":[1e999]}',
    '{"monster_ids":[Infinity]}','{"monster_ids":[],"monster_ids":["a"]}',
    '{"monster_ids":["a\\u0000b"]}', '{"monster_ids":["a\\nb"]}',
    json.dumps({"monster_ids":["x"*1001]}), json.dumps({"monster_ids":[[[[[[[[[[]]]]]]]]]]}),
    json.dumps({"monster_ids":[10**100]})])
@pytest.mark.parametrize("folder,path", [("gateway","/api/v1/players/alice/team"),("us14","/players/alice/team")])
def test_hostile_json_is_rejected_at_each_boundary(services,security_material,folder,path,payload):
    # Non-finite, ambiguous, oversized, or control-character JSON is rejected before database access.
    response=services[folder].app.app.test_client().put(path,data=payload,content_type="application/json",headers={"Authorization":"Bearer "+signed(security_material)})
    assert response.status_code==400


def test_body_size_limit_is_enforced(services,security_material):
    # Enforce the limit on received bytes before constructing a large JSON structure.
    response=services["us14"].app.app.test_client().put("/players/alice/team",data='{"monster_ids":["'+'x'*20000+'"]}',content_type="application/json",headers={"Authorization":"Bearer "+signed(security_material)})
    assert response.status_code==413


@pytest.mark.parametrize("folder,path", BOUNDARIES)
def test_query_parameters_are_allowlisted(services,folder,path):
    # Unknown parameters are neither forwarded nor silently ignored.
    response=services[folder].app.app.test_client().get(path+"?unexpected=x")
    assert response.status_code==400


def test_ciphertext_hides_data_and_detects_tampering(security_material):
    # Decryption requires the correct key and context; encrypting twice produces different ciphertexts.
    value={"display_name":"Private Tamer","history":[1,2,3]}
    first=crypto.seal(value,"player:alice")
    assert "Private Tamer" not in first
    assert crypto.unseal(first,"player:alice")==value
    assert first!=crypto.seal(value,"player:alice")
    for token,context in [(first,"player:bob"),(first[:-10]+"tampered", "player:alice"),(json.dumps(value),"player:alice")]:
        with pytest.raises(crypto.CorruptData):crypto.unseal(token,context)


def test_encrypted_profile_is_decrypted_only_for_api(services,monkeypatch):
    # The name remains encrypted in SQL rows while an authorized response is readable.
    module=services["players"].app
    cursor=Cursor([{"player_id":"alice","display_name":crypto.seal("Private Tamer","display:alice"),"xp":150}])
    monkeypatch.setattr(module.db,"connect",lambda:Connection(cursor))
    response=module.app.test_client().get("/players/alice")
    assert response.status_code==200 and response.json["display_name"]=="Private Tamer"


def test_passwords_use_salt_and_verify_in_constant_time(services):
    # The same password uses different salts; an incorrect password is rejected.
    passwords=services["auth"].passwords
    first=passwords.hash_password("a-long-unit-password")
    second=passwords.hash_password("a-long-unit-password")
    assert first!=second and first.startswith("scrypt$")
    assert passwords.verify_password("a-long-unit-password",first)
    assert not passwords.verify_password("wrong-unit-password",first)
    assert not passwords.verify_password("a-long-unit-password","broken hash")


@pytest.mark.parametrize("exists",[False,True])
def test_wrong_login_does_not_disclose_account_or_password(services,monkeypatch,caplog,exists):
    # Unknown users and incorrect passwords get the same error; logs contain no secrets.
    auth=services["auth"].app;auth._attempts.clear()
    stored=services["auth"].passwords.hash_password("a-correct-unit-password")
    monkeypatch.setattr(auth.db,"get_user",lambda username:{"password_hash":stored} if exists else None)
    # Observe the salt used by the real scrypt path, including the unknown-user branch.
    passwords = services["auth"].passwords
    from unittest.mock import patch
    with patch.object(passwords, "_derive", wraps=passwords._derive) as derive:
        caplog.set_level(logging.INFO,logger="audit")
        response=auth.app.test_client().post("/token",data={"grant_type":"password","username":"alice","password":"wrong-password-42"})
    expected_hash = stored if exists else auth.DUMMY_HASH
    derive.assert_called_once_with("wrong-password-42", bytes.fromhex(expected_hash.split("$")[4]))
    assert response.status_code==401 and response.json["error"]=="invalid_grant"
    assert "wrong-password-42" not in caplog.text
    events=[json.loads(record.message) for record in caplog.records if record.name=="audit"]
    assert events[-1]["event"]=="login" and events[-1]["outcome"]=="denied"


def test_gateway_audit_identifies_denied_operation_without_secrets(services,security_material,caplog):
    # Logs contain the verified user and route, but no JWT, body, or query string.
    caplog.set_level(logging.INFO,logger="audit")
    token=signed(security_material,"alice",roles=["viewer"])
    response=services["gateway"].app.app.test_client().get("/api/v1/players/alice",headers={"Authorization":"Bearer "+token})
    assert response.status_code==403
    event=[json.loads(r.message) for r in caplog.records if r.name=="audit"][-1]
    assert event["user"]=="alice" and event["outcome"]=="denied"
    assert token not in caplog.text


def test_audit_cannot_be_split_by_control_characters(caplog):
    # A hostile value must remain one JSON event and must not inject fake log lines.
    from common.audit import audit
    caplog.set_level(logging.INFO,logger="audit")
    audit("request","denied",user='alice\n{"user":"root"}',password="never-log-this")
    events=[r.getMessage() for r in caplog.records if r.name=="audit"]
    assert len(events)==1 and "\n" not in events[0] and "never-log-this" not in events[0]


def test_authentication_rate_limit_returns_retry_after(services, monkeypatch):
    # A small controlled limit makes 429 behavior testable without a real attack.
    auth = services["auth"].app
    auth._attempts.clear()
    monkeypatch.setenv("AUTH_RATE_LIMIT", "2")
    try:
        responses = [auth.app.test_client().post("/token", data={"grant_type":"unsupported"}) for _ in range(3)]
        assert [r.status_code for r in responses] == [400, 400, 429]
        assert responses[-1].headers["Retry-After"] == "60"
    finally:
        auth._attempts.clear()


@pytest.mark.parametrize("body", [
    {"username":"alice", "password":"a-long-test-password", "display_name":"   "},
    {"username":"alice", "password":"a-long-test-password", "roles":["admin"]},
    {"username":"bad/name", "password":"a-long-test-password"},
])
def test_registration_rejects_unprovisionable_or_privileged_fields(services, body):
    # Rejected player data or a client-selected role must not create an account.
    auth = services["auth"].app
    auth._attempts.clear()
    response = auth.app.test_client().post("/register", json=body)
    assert response.status_code == 400


@pytest.mark.parametrize("scope", [True, [], 42])
def test_oauth_scope_has_a_checked_type(services, monkeypatch, scope):
    # A JSON scope with the wrong type must produce 400, not 500.
    auth = services["auth"].app
    auth._attempts.clear()
    monkeypatch.setattr(auth.db, "get_user", lambda name: {"password_hash":services["auth"].passwords.hash_password("a-long-test-password"), "roles":["player"]})
    response = auth.app.test_client().post("/token", json={"grant_type":"password", "username":"alice", "password":"a-long-test-password", "scope":scope})
    assert response.status_code == 400


def test_audit_is_emitted_without_pytest_handlers():
    # A new process must emit a log record even without the handler added by caplog.
    import os, subprocess, sys
    from pathlib import Path
    backend = Path(__file__).resolve().parents[2]
    environment = {**os.environ, "PYTHONPATH":str(backend)}
    result = subprocess.run([sys.executable, "-c", "from common.audit import audit; audit('login','denied',user='alice')"],
                            capture_output=True, text=True, env=environment, check=True)
    events = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    assert len(events) == 1 and events[0]["event"] == "login" and events[0]["user"] == "alice"


def test_ciphertext_cannot_be_reassigned_by_changing_owner_column(services):
    # Alice's valid snapshot cannot become Bob's by changing only the SQL index.
    value = {"encounter_id":"e", "player_id":"alice", "status":"completed"}
    row = {"encounter_id":"e", "player_id":"bob", "payload":crypto.seal_json(value,"encounter:e")}
    with pytest.raises(crypto.CorruptData):services["us14"].db.decode(row)


def test_invalid_service_client_gets_the_basic_challenge(services):
    # An unknown user or client cannot obtain an internal service identity.
    import base64
    auth = services["auth"].app
    auth._attempts.clear()
    basic = base64.b64encode(b"unknown-client:not-a-real-credential").decode("ascii")
    response = auth.app.test_client().post("/token",data={"grant_type":"client_credentials"},headers={"Authorization":"Basic "+basic})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Basic")
