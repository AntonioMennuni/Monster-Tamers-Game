# Add cases for the new password policy and protected images to the security suite.
#
# The first 16 cases remain unchanged. This generator handles only later requests
# and must be run before opening the collection in Bruno.
# It contains no real passwords and sends no requests while generating files.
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
    explanation = f"Scopo: {note}\nAttesa: HTTP {status}. Eseguire tutta la cartella security in ordine."
    (DESTINATION / f"{index:02d}.yml").write_text(request_yaml(document, explanation), encoding="utf-8")


def generate():
    # Negative cases do not create accounts; positive cases use a new username.
    DESTINATION.mkdir(parents=True, exist_ok=True)
    invalid = [
        ("Password sotto 15 caratteri", "luna prato nev", "Il minimo deve essere applicato da Auth anche senza il frontend."),
        ("Password oltre 128 caratteri", "luna " + "x" * 124, "Una password troppo lunga deve essere rifiutata prima dell'hashing."),
        ("Password nella blocklist", "qwertyuiopasdfgh", "Una lunghezza valida non basta se la scelta e comune e prevedibile."),
        ("Password ripetitiva", "passwordpassword", "Ripetere la stessa parola non rende sicura la password."),
        ("Password con tab", "nebbia\tlanterna castagno", "Gli spazi sono ammessi, i caratteri di controllo no."),
        ("Password di tipo booleano", True, "Auth deve rifiutare un tipo JSON diverso dalla stringa."),
    ]
    for index, (name, password, note) in enumerate(invalid, 17):
        write_case(index, name, "POST", "/register", 400, note,
                   body={"username":"policy_{{runId}}", "password":password},
                   checks='expect(res.body.error).to.equal("invalid_request"); expect(res.body.message).to.be.a("string").and.not.to.equal("");')
    write_case(23, "Password uguale allo username", "POST", "/register", 400,
               "Lo username intero non deve essere riutilizzato come password, neppure con maiuscole diverse.",
               body={"username":"policy_username_demo", "password":"POLICY_USERNAME_DEMO"},
               checks='expect(res.body.error).to.equal("invalid_request");')
    write_case(24, "Registrazione con frase di 15 caratteri", "POST", "/register", 201,
               "Questa fixture ha solo minuscole e spazi: nessun numero, simbolo o maiuscola e obbligatorio.",
               body={"username":"phrase_{{runId}}", "password":"luna prato neve"},
               checks='expect(res.body.registered).to.equal(true); bru.setVar("phrasePlayerId", res.body.player_id);')
    write_case(25, "Login con frase e spazi", "POST", "/token", 200,
               "Il form OAuth2 deve conservare gli spazi e consentire il login dell'account appena creato.",
               body="grant_type=password&username=phrase_{{runId}}&password=luna%20prato%20neve", form=True,
               checks='expect(res.body.player_id).to.equal(bru.getVar("phrasePlayerId")); expect(res.body.access_token).to.be.a("string"); bru.setVar("phraseToken", res.body.access_token);')
    write_case(26, "Profilo dell account con passphrase", "GET", "/api/v1/players/{{phrasePlayerId}}", 200,
               "Login e provisioning restano funzionanti con la nuova policy; il nuovo profilo parte da zero XP.",
               headers=[{"name":"Authorization", "value":"Bearer {{phraseToken}}"}],
               checks='expect(res.body.player_id).to.equal(bru.getVar("phrasePlayerId")); expect(res.body.xp).to.equal(0);')
    write_case(27, "JPEG senza token rifiutato", "GET", "/api/v1/catalog/monsters/diavolo-di-manchester/image", 401,
               "Il formato JPEG non deve rendere pubblico l'endpoint protetto delle immagini.")
    write_case(28, "JPEG con token valido", "GET", "/api/v1/catalog/monsters/diavolo-di-manchester/image", 200,
               "La stessa immagine deve arrivare attraverso il Gateway con un bearer valido.",
               headers=[{"name":"Authorization", "value":"Bearer {{phraseToken}}"}],
               checks='expect(res.headers["content-type"]).to.include("image/jpeg"); expect(Number(res.headers["content-length"])).to.be.greaterThan(1000);')
    print("Suite sicurezza: 28 richieste, inclusi policy delle password e JPEG protetti.")


if __name__ == "__main__":
    generate()
