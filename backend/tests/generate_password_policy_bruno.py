# Add cases for the new password policy and protected images to the security suite.
# The first 16 cases remain unchanged. This generator handles only later
# requests; run it before opening the collection in Bruno. It contains no real
# passwords and sends no requests while generating files.
import json
from pathlib import Path

from generate_bruno import request_yaml

DESTINATION = Path(__file__).parent / "bruno/security"


def write_case(index, name, method, path, status, note, body=None, checks="", before="", headers=None, form=False):
    # Write the request and comments; assertions distinguish expected rejections from failures.
    http = {"method":method, "url":"{{gatewayUrl}}" + path,
            "headers":headers if headers is not None else [{"name":"Authorization", "value":""}]}
    if body is not None:
        http["headers"].append({"name":"Content-Type", "value":"application/x-www-form-urlencoded" if form else "application/json"})
        http["body"] = {"type":"text", "data":body if form else json.dumps(body)}
    scripts = []
    if before:
        scripts.append({"type":"before-request", "code":before})
    if checks:
        scripts.append({"type":"tests", "code":f'test({json.dumps(name)}, function () {{\n{checks}\n}});'})
    document = {"info":{"name":name, "type":"http", "seq":index}, "http":http,
                "runtime":{"assertions":[{"expression":"res.status", "operator":"eq", "value":str(status)}], "scripts":scripts}}
    explanation = f"Purpose: {note}\nExpected HTTP: {status}. Run the security folder in sequence order."
    (DESTINATION / f"{index:02d}.yml").write_text(request_yaml(document, explanation), encoding="utf-8")


def generate():
    # Negative cases do not create accounts; positive cases use a new username.
    DESTINATION.mkdir(parents=True, exist_ok=True)
    invalid = [
        ("Password sotto 15 caratteri", "luna prato nev", "Auth must enforce the minimum length even without the frontend."),
        ("Password oltre 128 caratteri", "luna " + "x" * 124, "An oversized password must be rejected before hashing."),
        ("Password nella blocklist", "qwertyuiopasdfgh", "A valid length is not enough if the choice is common and predictable."),
        ("Password ripetitiva", "passwordpassword", "Repeating the same word does not make a password secure."),
        ("Password con tab", "nebbia\tlanterna castagno", "Spaces are allowed; control characters are not."),
        ("Password di tipo booleano", True, "Auth must reject a JSON value that is not a string."),
    ]
    for index, (name, password, note) in enumerate(invalid, 17):
        write_case(index, name, "POST", "/register", 400, note,
                   body={"username":"policy_{{runId}}", "password":password},
                   checks='expect(res.body.error).to.equal("invalid_request"); expect(res.body.message).to.be.a("string").and.not.to.equal("");')
    write_case(23, "Password uguale allo username", "POST", "/register", 400,
               "The full username must not be reused as the password, even with different capitalization.",
               body={"username":"policy_username_demo", "password":"POLICY_USERNAME_DEMO"},
               checks='expect(res.body.error).to.equal("invalid_request");')
    write_case(24, "Registrazione con frase di 15 caratteri", "POST", "/register", 201,
               "This fixture uses only lowercase letters and spaces; digits, symbols, and uppercase letters are optional.",
               body={"username":"phrase_{{runId}}", "password":"luna prato neve"},
               checks='expect(res.body.registered).to.equal(true); bru.setVar("phrasePlayerId", res.body.player_id);')
    write_case(25, "Login con frase e spazi", "POST", "/token", 200,
               "The OAuth2 form must preserve spaces and allow login to the newly created account.",
               body="grant_type=password&username=phrase_{{runId}}&password=luna%20prato%20neve", form=True,
               checks='expect(res.body.player_id).to.equal(bru.getVar("phrasePlayerId")); expect(res.body.access_token).to.be.a("string"); bru.setVar("phraseToken", res.body.access_token);')
    write_case(26, "Profilo dell account con passphrase", "GET", "/api/v1/players/{{phrasePlayerId}}", 200,
               "Login and provisioning still work with the new policy; the new profile starts with zero XP.",
               headers=[{"name":"Authorization", "value":"Bearer {{phraseToken}}"}],
               checks='expect(res.body.player_id).to.equal(bru.getVar("phrasePlayerId")); expect(res.body.xp).to.equal(0);')
    write_case(27, "JPEG senza token rifiutato", "GET", "/api/v1/catalog/monsters/braciacoda/image", 401,
               "JPEG format must not make the protected image endpoint public.")
    write_case(28, "JPEG con token valido", "GET", "/api/v1/catalog/monsters/braciacoda/image", 200,
               "The same image must be available through the Gateway with a valid bearer token.",
               headers=[{"name":"Authorization", "value":"Bearer {{phraseToken}}"}],
               checks='expect(res.headers["content-type"]).to.include("image/jpeg"); expect(Number(res.headers["content-length"])).to.be.greaterThan(1000);')
    print("Security suite: 28 requests, including password-policy and protected JPEG cases.")


if __name__ == "__main__":
    generate()
