# Monster Tamers

## 1. Gruppo

**Nome del gruppo:** GASER

| Nome    | Cognome       | Email |
|LUIGI|   |MILONE|        |l.milone@studenti.unipi.it|
|ANTONIO| |MENNUNI|       |a.mennuni@studenti.unipi.it|
|CLUDIO|  |CINGILLO|      |c.cingillo@studenti.unipi.it|
|STEFANO| |SANTOMAGGIO|   |s.santomaggio@studenti.unipi.it|

## 2. Architettura e stato attuale

Il browser usa esclusivamente il Gateway HTTPS su `localhost:8000`. Il frontend Apache e un container separato, sulla rete Docker `bridge`, fuori dalla rete Compose del backend. Le regole, i risultati, gli XP e i premi sono calcolati dal backend.

![Diagramma del progetto](docs/architecture.png)

Il diagramma rappresenta i sei servizi applicativi, incluso Auth, e i cinque database dedicati. Il [modello delle minacce](THREAT_MODEL.md) dettaglia i confini di fiducia e i controlli sui flussi autenticati. Responsabilità e recupero sono descritti in [system-design.md](docs/system-design.md); i flussi di accesso e comunicazione in [ms _architecture_and_comm.txt](<docs/ms _architecture_and_comm.txt>).

| Servizio | Responsabilita e persistenza | Database dedicato |
|---|---|---|
| Gateway | Instradamento, controllo JWT, proprieta, scope e audit | Nessuno |
| Auth | Registrazione, credenziali, ruoli e JWT | `mysql-auth` |
| Catalogo US-10 | Catalogo di 40 mostri, caratteristiche e immagini | `mysql-us10` |
| Collezione US-06 | Mostri posseduti, potenziamenti, premi e ricevute idempotenti | `mysql-us06` |
| Giocatori | Profilo, XP cumulativi e accrediti idempotenti | `mysql-players` |
| Incontri US-14 | Squadre, simulazione, snapshot, storico e recupero | `mysql-us14` |

Il backend comprende **sei container applicativi e cinque MySQL**: undici
container. Solo il Gateway pubblica una porta. Ogni servizio possiede credenziali, volume e rete dati propri; nessun servizio legge il database di un altro. Auth prepara profilo e collezione tramite API HTTPS, senza SQL fra database.

Il gioco mantiene squadre di 1-3 mostri e punteggi con pesi 7/6/3/5.
Incontri determina l'esito; Giocatori assegna 50/25/0 XP per vittoria/pareggio/
sconfitta e calcola le soglie premio ogni 150 XP. Gli XP
non sono consumati. Incontri sceglie il premio; Collezione registra la proprieta. Gli effetti remoti sono idempotenti e un incontro `pending` si riprende con `/resolve`.

Le card associano 40 club ai mostri esistenti, con immagini 3D e nomi dedicati. Identificativi, caratteristiche, rarità e regole rimangono invariati. La formazione è visibile prima dell'incontro; le card degli avversari compaiono nei risultati, con le caratteristiche iniziali e i progressi separati.

## 3. Sicurezza e autenticazione

### Trasporto, input e dati

- HTTPS fra browser, Gateway e microservizi; TLS verificato verso MySQL. Ogni endpoint
  ha un certificato self-signed con hostname/SAN, e i chiamanti verificano il bundle. Nessuna opzione `verify=False` o TLS disattivato.
- Controlli in **ogni microservizio**, anche sulle chiamate dirette: dimensione del
  body 16 KiB, JSON finito e senza chiavi duplicate, profondita e liste limitate, testo stampabile, lunghezze massime, identificativi e parametri ammessi. Gli input ostili sono rifiutati con `400` o `413`, senza correzioni silenziose.
- Query SQL parametrizzate; nomi, password e altri dati ricevuti non diventano codice.
- Fernet con chiavi diverse per servizio cifra account Auth (nome utente, hash e ruoli),
  nomi dei profili, squadre, snapshot degli incontri e ricevute degli effetti.
  I record cifrati sono verificati prima della lettura; un record corrotto non viene
  restituito come dato valido. Le API autorizzate ricevono il contenuto decifrato.
- Password degli utenti con **hash scrypt, salt casuale e confronto a tempo costante**.
  Non e conservata una password reversibile: nel record cifrato e salvato l'hash.
  Un utente inesistente e una password errata hanno lo stesso errore; si calcola
  scrypt anche per l'utente inesistente.
- Password MySQL, chiavi Fernet, chiavi JWT e credenziali dei servizi sono file Docker
  secrets. Nessun valore di produzione predefinito nei sorgenti o nel Compose.
- I dati pubblici del catalogo e i metadati necessari a query/indici, inclusi    identificativi,
  XP numerici, caratteristiche correnti e stato `pending/completed`, restano in chiaro.
  La cifratura applicativa non equivale alla cifratura dell'intero volume MySQL.

### OAuth2 e verifica decentralizzata

Si usa il **Resource Owner Password Credentials Grant**, come richiesto dal progetto
(RFC 6749, sezione 4.3). `POST /token` accetta un form
`application/x-www-form-urlencoded` con `grant_type=password`, `username`, `password`
e, facoltativamente, `scope`. E disponibile anche il body JSON usato negli esempi didattici.
Il flusso e adottato per questo progetto; non e un'implementazione OpenID Connect.

Auth emette access token **JWT RS256 della durata di 300 secondi**, con
`iss`, `aud`, `sub`, `iat`, `exp`, `roles`, `scope` e `jti`.
La chiave privata e montata soltanto in Auth. Gateway e servizi verificano
**localmente** firma, algoritmo fisso RS256, issuer, audience, scadenza, claim,
ruolo, scope e proprieta dei dati. Non effettuano introspection a ogni richiesta.
Il Gateway inoltra il bearer originale; i servizi ripetono i controlli.

| Identita | Permessi |
|---|---|
| `player` | Catalogo e operazioni sui propri progressi |
| `viewer` | Consultazione del catalogo; nessun accesso al gioco |
| `admin` | Provisioning e fixture, assegnabile soltanto dalla CLI amministrativa |
| `service:us06` | Lettura del catalogo per assegnare i mostri iniziali |
| `service:us14` | Lettura del catalogo e applicazione degli effetti in Giocatori/Collezione |
| `service:auth` | Provisioning idempotente di profilo e collezione al login |

US-10 usa le stesse route (`/monsters`, `/monsters/{monster_id}` e la route
dell'immagine) per Gateway, US-06 e US-14. La policy autorizza `player`/`viewer`
per la consultazione utente e `service:us06`/`service:us14` per le chiamate
interne; non esistono route duplicate sotto `/internal/monsters`.

La registrazione pubblica assegna sempre `player`: il client non sceglie i ruoli.
Un giocatore non puo cambiare ID nel percorso per leggere o modificare un altro
account, ne usare le API interne per attribuirsi XP, mostri o potenziamenti.
`401` indica token/credenziali mancanti o non validi, con challenge Bearer;
`403` indica permessi, scope o proprieta insufficienti. Il token endpoint restituisce
`401 invalid_grant` per credenziali errate, secondo la convenzione del laboratorio.

Le identita us06/us14 ottengono un token di servizio con `client_credentials` e
credenziale casuale propria; lo conservano fino al rinnovo. Anche questi JWT sono
verificati localmente. I ruoli interni non possono essere richiesti da un giocatore.

Il frontend invia la password solo per registrazione/login e conserva il JWT in
`sessionStorage`, limitato alla scheda. Anche le immagini protette sono scaricate
con un bearer header. **Esci** elimina il token dalla scheda; senza refresh token o
lista di revoca, un access token gia emesso resta valido fino alla scadenza di cinque
minuti. Lo stesso limite vale per cambi di ruolo o cancellazioni dell'account.

### Audit e controlli automatici

Gateway e Auth registrano eventi JSON con tempo UTC, identita verificata, operazione
ed esito. I log non includono body, password, token o query string; caratteri esterni
sono limitati/escapati. Il log HTTP grezzo e disattivato. Giocatori registra una lettura
profilo strutturata, usata anche dal coordinatore del test di guasto.

Il login ha un limite locale di richieste (`429`, `Retry-After`); non sostituisce una
protezione distribuita contro gli attacchi volumetrici. I container applicativi,
frontend e database girano con utenti non root.

La pipeline [ci.yml](.github/workflows/ci.yml), copiata anche in
[docs/workflows](docs/workflows/ci.yml), esegue:

1. Test pytest e suite Bruno. Per T12, [verify-audit-logs.py](backend/tests/verify-audit-logs.py) esegue registrazione, login riuscito e rifiutato, letture consentite e negate. Cerca le password di prova e il JWT emesso nei log degli undici container del backend.
2. Bandit sul codice Python, pip-audit su dipendenze dirette e transitive di ogni servizio.
3. ESLint con controlli di sicurezza sul JavaScript e `npm audit`.
4. Per T14 la CI rifiuta qualsiasi file tracciato da Git sotto `backend/secrets/`, anche se aggiunto forzatamente. Trivy analizza il repository e cerca separatamente segreti riconoscibili nelle immagini costruite, a tutte le severità.
5. **Gate HIGH/CRITICAL senza `--ignore-unfixed`**: una scansione fallita blocca il job.

Per T17 il workflow ripete le scansioni ogni lunedì alle 04:17 UTC sul branch predefinito. Nelle esecuzioni pianificate o manuali, la variabile GitHub `DEPLOYED_IMAGES` permette di verificare anche le immagini distribuite da un registry, indicando un riferimento scaricabile `immagine@sha256:digest` per riga. Se la variabile è vuota, la scansione riguarda le immagini ricostruite dal progetto.

Le dipendenze sono fissate nei requirements e nel package lock. Dependabot e
configurato in [.github/dependabot.yml](.github/dependabot.yml); gli alert e gli
aggiornamenti di sicurezza vanno abilitati nelle impostazioni del repository GitHub.
Un report positivo vale per immagini e database delle vulnerabilita usati in quella
esecuzione: le analisi vanno ripetute dopo aggiornamenti e prima della consegna.

## 4. OpenAPI

Le specifiche OpenAPI 3.1 sono JSON validi anche come YAML e descrivono bearer JWT,
errori di autorizzazione, registrazione e password grant:

- [Gateway](backend/gateway/openapi.yaml)
- [Auth](backend/auth/openapi.yaml)
- [Catalogo](backend/us10/openapi.yaml)
- [Collezione](backend/us06/openapi.yaml)
- [Giocatori](backend/players/openapi.yaml)
- [Incontri](backend/us14/openapi.yaml)

Le copie JSON sono in [docs/openapi](docs/openapi). Le API del gioco hanno prefisso
`/api/v1`; `/register`, `/token` e `/health` sono separati. Auth e le API interne
non pubblicano porte sull'host.

## 5. Get Started

Requisiti: Docker Desktop/Engine Linux attivo, Compose >= 2.24.4, connessione Internet alla prima build. Python >= 3.12 serve per pytest e analisi locali.
I comandi partono dalla radice del progetto. Docker Compose e gli altri comandi Docker sono multipiattaforma; gli esempi Windows e Linux/macOS sono distinti quando cambia la sintassi della shell.

### Certificati, chiavi e password

Windows:
```powershell
.\scripts\make-secrets.ps1
```

Linux/macOS:
```sh
sh scripts/make-secrets.sh
```

Lo script usa Python con cryptography, se disponibile, oppure un helper Docker.
Funziona anche su Google Drive tramite `docker cp`. Genera segreti casuali e preserva le chiavi dei dati gia presenti. La cartella `backend/secrets` e esclusa da Git e dalle immagini.

**Non eliminare o rigenerare le chiavi Fernet/lookup senza migrare i dati.** Farne una
copia protetta insieme ai backup. `make-secrets.ps1 -Force` ruota soltanto i certificati
TLS; su Linux/macOS usare `sh scripts/make-secrets.sh --rotate-tls`. Le chiavi JWT e
quelle dei dati esistenti sono conservate. Per una rotazione JWT
pianificata occorre sostituire la coppia, ricreare i servizi e rifare il login.

I volumi Docker usano nomi di progetto
espliciti, quindi non dipendono dal percorso della copia locale.

Per il browser locale fidarsi dei soli certificati del progetto:

Windows:
```powershell
Import-Certificate -FilePath .\backend\secrets\apache\server.crt -CertStoreLocation Cert:\CurrentUser\Root
Import-Certificate -FilePath .\backend\secrets\gateway\server.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Su macOS:

```sh
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain backend/secrets/apache/server.crt
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain backend/secrets/gateway/server.crt
```

Linux:
```sh
sudo install -m 0644 backend/secrets/apache/server.crt /usr/local/share/ca-certificates/monster-tamers-apache.crt
sudo install -m 0644 backend/secrets/gateway/server.crt /usr/local/share/ca-certificates/monster-tamers-gateway.crt
sudo update-ca-certificates
```

### Backend

docker compose -f backend/docker-compose.yml up --build -d --wait --wait-timeout 240
docker compose -f backend/docker-compose.yml ps


Attesi undici container `healthy` e `status: ok`. MySQL non deve essere installato sul PC. Schemi e catalogo sono inizializzati automaticamente; l'account vero si crea da registrazione e il provisioning crea profilo e collezione iniziale. Il backend non crea più giocatori demo all'avvio. Eventuali record demo già presenti nei volumi persistenti restano lì finché non si azzerano esplicitamente i database.

I vecchi volumi mantengono le vecchie password MySQL: spostare le credenziali nel secret file non cambia automaticamente un account gia nel database. Prima di riutilizzare un deployment precedente occorre aggiornare le password dei suoi account MySQL, mantenendo chiavi e dati. Non usare `down --volumes` per risolvere un problema di credenziali sui dati che si vogliono conservare.

Per azzerare tutti i database del backend, eliminare i dati persistenti ed eseguire poi la build:

docker compose -f backend/docker-compose.yml down --volumes --remove-orphans
docker compose -f backend/docker-compose.yml up --build -d --wait --wait-timeout 240

Il primo comando elimina i volumi MySQL: account, collezioni, XP e storico vengono cancellati definitivamente. Il secondo ricrea e avvia il backend; schemi e catalogo vengono inizializzati nuovamente. Certificati, secrets locali e frontend separato non vengono eliminati.

### Frontend

Windows:
```powershell
docker build -t monster-tamers-frontend ./frontend
docker run --rm --name monster-tamers-frontend --network bridge -p 127.0.0.1:8080:8080 `
  --mount "type=bind,source=$($PWD.Path)\backend\secrets\apache\server.crt,target=/run/secrets/server.crt,readonly" `
  --mount "type=bind,source=$($PWD.Path)\backend\secrets\apache\server.key,target=/run/secrets/server.key,readonly" `
  monster-tamers-frontend
```

Su Windows PowerShell il comando Docker usa il carattere di continuazione `` ` ``
e il percorso `$PWD.Path`.

Su Linux/macOS:
```sh
docker build -t monster-tamers-frontend ./frontend
docker run --rm --name monster-tamers-frontend --network bridge \
  -p 127.0.0.1:8080:8080 \
  --mount "type=bind,source=$(pwd)/backend/secrets/apache/server.crt,target=/run/secrets/server.crt,readonly" \
  --mount "type=bind,source=$(pwd)/backend/secrets/apache/server.key,target=/run/secrets/server.key,readonly" \
  monster-tamers-frontend
```

Aprire **https://localhost:8080**, registrarsi e accedere. Username di 3-32 caratteri
ASCII (`A-Z`, `a-z`, numeri, `_`, `.`, `-`); password di 15-128 caratteri stampabili, con spazi ammessi e senza obbligo di maiuscole, numeri o simboli. Auth rifiuta password comuni, uguali allo username o composte da brevi sequenze ripetute. Il controllo usa una blocklist locale; dettagli e fonte in [PASSWORD_POLICY.md](backend/auth/PASSWORD_POLICY.md).
Al primo login vengono preparati profilo e tre comuni iniziali. E possibile
consultare catalogo/collezione, preparare la squadra, avviare incontri, leggere XP, storico e recuperare un incontro pendente. Dopo cinque minuti occorre rifare il login.

### Esempio API da Windows PowerShell

Windows:
```powershell
$credentials = Get-Credential -Message 'Username e password Monster Tamers'
$registration = @{username=$credentials.UserName; password=$credentials.GetNetworkCredential().Password} | ConvertTo-Json
Invoke-RestMethod https://localhost:8000/register -Method Post -ContentType application/json -Body $registration
$login = @{grant_type='password'; username=$credentials.UserName; password=$credentials.GetNetworkCredential().Password}
$session = Invoke-RestMethod https://localhost:8000/token -Method Post -ContentType application/x-www-form-urlencoded -Body $login
$headers = @{Authorization="Bearer $($session.access_token)"}
$player = $session.player_id
$api = 'https://localhost:8000/api/v1'
$collection = Invoke-RestMethod "$api/players/$player/collection" -Headers $headers
$team = @{monster_ids=@($collection.items[0].id)} | ConvertTo-Json
Invoke-RestMethod "$api/players/$player/team" -Headers $headers -Method Put -ContentType application/json -Body $team
$body = @{request_id=[guid]::NewGuid().ToString()} | ConvertTo-Json
Invoke-RestMethod "$api/players/$player/encounters" -Headers $headers -Method Post -ContentType application/json -Body $body
Invoke-RestMethod "$api/players/$player" -Headers $headers
```

Su Linux/macOS, usando Bash, `curl` e Python 3.12 o successivo. Il bundle CA verifica il certificato locale del Gateway:
```sh
ca=backend/secrets/ca-bundle.pem
api=https://localhost:8000/api/v1
read -r -p 'Username: ' username
read -r -s -p 'Password: ' password
printf '\n'
payload=$(USERNAME="$username" PASSWORD="$password" python3 -c 'import json,os; print(json.dumps({"username":os.environ["USERNAME"],"password":os.environ["PASSWORD"]}))')
curl --cacert "$ca" -sS https://localhost:8000/register -H 'Content-Type: application/json' -d "$payload"
session=$(curl --cacert "$ca" -sS https://localhost:8000/token -H 'Content-Type: application/x-www-form-urlencoded' --data-urlencode 'grant_type=password' --data-urlencode "username=$username" --data-urlencode "password=$password")
token=$(printf '%s' "$session" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
player=$(printf '%s' "$session" | python3 -c 'import json,sys; print(json.load(sys.stdin)["player_id"])')
collection=$(curl --cacert "$ca" -sS "$api/players/$player/collection" -H "Authorization: Bearer $token")
monster_id=$(printf '%s' "$collection" | python3 -c 'import json,sys; print(json.load(sys.stdin)["items"][0]["id"])')
team=$(MONSTER_ID="$monster_id" python3 -c 'import json,os; print(json.dumps({"monster_ids":[os.environ["MONSTER_ID"]]}))')
curl --cacert "$ca" -sS "$api/players/$player/team" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' -X PUT -d "$team"
request_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
body=$(REQUEST_ID="$request_id" python3 -c 'import json,os; print(json.dumps({"request_id":os.environ["REQUEST_ID"]}))')
curl --cacert "$ca" -sS "$api/players/$player/encounters" -H "Authorization: Bearer $token" -H 'Content-Type: application/json' -d "$body"
curl --cacert "$ca" -sS "$api/players/$player" -H "Authorization: Bearer $token"
```

Per un account esistente saltare `/register`. `201` indica un incontro nuovo;
lo stesso `request_id` restituisce il risultato precedente con `200`. `202` indica
effetti pendenti: riprendere con `/encounters/{encounter_id}/resolve` e body `{}`.

Per fermare il backend conservando i dati: `docker compose -f backend/docker-compose.yml down`.
Il frontend si ferma con `Ctrl+C` nel suo terminale.

### Demo manuale con due giocatori

Alice e Bob indicano due account distinti. Se sono già registrati, iniziare dal login. Aprire il gioco su `https://localhost:8080` in due profili browser diversi e accedere con un giocatore per profilo. Tenere entrambi aperti per confrontare i dati durante la partita.

1. **Stato iniziale.** Per ciascun giocatore annotare XP, mostri in collezione e numero di incontri. Dalla propria collezione scegliere una squadra e premere **Salva squadra**. Usare formazioni riconoscibili, ad esempio un mostro per Alice e due per Bob.
2. **Indipendenza.** Giocare un incontro con Alice. Annotare l'esito e gli XP assegnati, quindi aggiornare la pagina di Bob. La squadra, gli XP e lo storico di Bob devono coincidere con quelli annotati prima dell'incontro di Alice.
3. **Primo premio.** Continuare con Alice fino a raggiungere o superare 150 XP, poi ripetere con Bob. Una vittoria vale 50 XP, un pareggio 25 e una sconfitta 0. Per ciascuno confrontare la collezione prima e dopo l'incontro che supera o raggiunge la soglia. Con una collezione iniziale il risultato atteso è un nuovo mostro, con gli XP conservati e la prossima soglia a 300. Se un incontro è `pending`, completarne il recupero come descritto nell'esempio API prima di iniziarne un altro.
#### 4. Verificare la proprietà della squadra

Eseguire i blocchi nell'ordine indicato, nella stessa finestra Windows PowerShell, con il Gateway avviato e il suo certificato locale già importato come descritto nella sezione 5. Il primo comando deve restituire lo stato del Gateway. Usare nei due prompt gli username effettivamente registrati. I token durano cinque minuti. Se una lettura restituisce `401`, rifare i login e ripetere il blocco interrotto.

```powershell
$gateway = 'https://localhost:8000'
Invoke-RestMethod "$gateway/health" -ErrorAction Stop

function Connect-DemoPlayer($label) {
    $username = Read-Host "Username di $label"
    $password = Read-Host "Password di $label" -AsSecureString
    $cred = [pscredential]::new($username, $password)
    $form = @{grant_type='password'; username=$cred.UserName; password=$cred.GetNetworkCredential().Password}
    $session = Invoke-RestMethod "$gateway/token" -Method Post -ContentType 'application/x-www-form-urlencoded' -Body $form -ErrorAction Stop
    if (!$session.player_id -or !$session.access_token) { throw "Login incompleto per $label" }
    [pscustomobject]@{
        Id = $session.player_id
        Url = "$gateway/api/v1/players/$($session.player_id)"
        Headers = @{Authorization="Bearer $($session.access_token)"}
    }
}
$alice = Connect-DemoPlayer 'Alice'
$bob = Connect-DemoPlayer 'Bob'
if ($alice.Id -eq $bob.Id) { throw 'Usare due account distinti.' }
"Giocatori autenticati: $($alice.Id), $($bob.Id)"
```

Scegliere un mostro presente solo nella collezione di Bob. Usare il token e il percorso di Alice per tutta la prova, così l'unica condizione non valida è il possesso del mostro.

```powershell
$itemsA = (Invoke-RestMethod "$($alice.Url)/collection" -Headers $alice.Headers -ErrorAction Stop).items
$itemsB = (Invoke-RestMethod "$($bob.Url)/collection" -Headers $bob.Headers -ErrorAction Stop).items
$onlyBob = $itemsB | Where-Object { $_.id -notin $itemsA.id } | Select-Object -First 1
if (!$onlyBob) { throw 'Far ottenere a Bob un mostro assente dalla collezione di Alice, poi ripetere il blocco.' }
$teamUrl = "$($alice.Url)/team"
$prima = Invoke-RestMethod $teamUrl -Headers $alice.Headers -ErrorAction Stop
$body = @{monster_ids=@($onlyBob.id)} | ConvertTo-Json
$rifiutoAtteso = $false
try {
    Invoke-RestMethod $teamUrl -Headers $alice.Headers -Method Put -ContentType 'application/json' -Body $body -ErrorAction Stop | Out-Null
} catch {
    $risposta = $_.Exception.Response
    if (!$risposta -or [int]$risposta.StatusCode -ne 400) { throw }
    $errore = $_.ErrorDetails.Message | ConvertFrom-Json -ErrorAction Stop
    if ($errore.error -ne 'invalid_team') { throw }
    $rifiutoAtteso = $true
}
if (!$rifiutoAtteso) { throw 'Il Gateway ha accettato il mostro di Bob.' }
$dopo = Invoke-RestMethod $teamUrl -Headers $alice.Headers -ErrorAction Stop
if ((ConvertTo-Json -InputObject @($prima.monster_ids) -Compress) -cne
    (ConvertTo-Json -InputObject @($dopo.monster_ids) -Compress)) {
    throw 'La squadra di Alice è cambiata.'
}
"OK: mostro $($onlyBob.id) rifiutato con 400 invalid_team; squadra di Alice invariata."
```

#### 5. Verificare la persistenza dopo un nuovo login

Completare gli incontri in sospeso. In caso di HTTP 401, ripetere i due login PowerShell del punto 4 e acquisire nuovamente entrambi i riepiloghi prima del logout. Salvare i dati dei due giocatori prima del logout. La funzione raccoglie XP, prossima soglia premio, ID della collezione, squadra in ordine e ID di tutti gli incontri, anche quando lo storico occupa più pagine.

```powershell
function Read-DemoState($player) {
    $url = $player.Url
    $headers = $player.Headers
    try {
        $profilo = Invoke-RestMethod $url -Headers $headers -ErrorAction Stop
        $collezione = Invoke-RestMethod "$url/collection" -Headers $headers -ErrorAction Stop
        $squadra = Invoke-RestMethod "$url/team" -Headers $headers -ErrorAction Stop
        $offset = 0
        $incontri = @(do {
            $pagina = Invoke-RestMethod "$url/encounters?limit=100&offset=$offset" -Headers $headers -ErrorAction Stop
            foreach ($incontro in $pagina.items) { $incontro.encounter_id }
            $offset += 100
        } while ($offset -lt $pagina.count))
    } catch {
        throw
    }
    [ordered]@{
        player_id = $player.Id
        xp = $profilo.xp
        prossima_soglia = $profilo.next_reward_at
        collezione = @($collezione.items | ForEach-Object { $_.id } | Sort-Object)
        squadra = @($squadra.monster_ids)
        incontri = $incontri
    } | ConvertTo-Json -Depth 5
}
$primaA = $primaB = $null
$primaA = Read-DemoState $alice
$primaB = Read-DemoState $bob
$primaA
$primaB
```

Per eseguire il logout della demo direttamente da PowerShell, dopo aver verificato entrambi i riepiloghi rimuovere le due sessioni dalla finestra corrente:

```powershell
Remove-Variable alice, bob
```

Questo comando elimina i riferimenti locali alle sessioni e conserva `$primaA` e `$primaB` per il confronto. I token già emessi restano validi fino alla scadenza. Le sessioni del browser sono indipendenti e il passaggio dal browser è facoltativo per questa verifica.

Tenere aperta la stessa finestra PowerShell e lasciare ferme le partite. Eseguire il blocco seguente per autenticarsi di nuovo con gli stessi due account nello stesso ordine e confrontare i dati. Il risultato atteso è una conferma per ciascun giocatore.

```powershell
$alice = Connect-DemoPlayer 'Alice'
$bob = Connect-DemoPlayer 'Bob'
& {
    if (!$primaA -or !$primaB) { throw 'Ripetere le letture prima del logout per entrambi i giocatori.' }
    if ((Read-DemoState $alice) -cne $primaA) { throw 'I dati di Alice differiscono dopo il login.' }
    if ((Read-DemoState $bob) -cne $primaB) { throw 'I dati di Bob differiscono dopo il login.' }
    "OK: progressi conservati per $($alice.Id)"
    "OK: progressi conservati per $($bob.Id)"
}
```

## 6. Test e analisi di sicurezza

Generare prima i segreti. Gli ambienti di test hanno nomi, porte e dati separati
(5101-5104, 5202/5204, 5300, 5301/8089 e 5400).

### Unit tests

Guida ai comandi: [COMANDI_UNIT_TESTS.md](backend/tests/test_guides/COMANDI_UNIT_TESTS.md).

Esegui i passaggi dalla root di `lab_project`. Su Windows usa PowerShell:

1. Crea l'ambiente virtuale:

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
```

2. Installa le dipendenze dei test:

```powershell
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
```

3. Esegui gli unit test:

```powershell
& $unitPython -B -m pytest backend/tests/unit -v --tb=line
```

Su Linux/macOS:

1. Crea l'ambiente virtuale:

```sh
python3 -m venv .venv-tests
```

2. Installa le dipendenze dei test:

```sh
.venv-tests/bin/python -m pip install -r backend/tests/requirements-unit.txt
```

3. Esegui gli unit test:

```sh
.venv-tests/bin/python -B -m pytest backend/tests/unit -q --tb=short
```

Le dipendenze HTTP/MySQL sono sostituite in memoria; le chiavi sono effimere. La suite conserva le verifiche del gioco e aggiunge test per firma, algoritmo, claim obbligatori, scadenza, scope, proprieta, input ostili, cifratura, scrypt e audit. I test delle regole di US-14 verificano anche il matchmaking in 1v1, 2v2 e 3v3: fascia del 25% inclusiva, arrotondamento della soglia, confronto dei totali di squadra e fallback casuale tra le squadre più vicine quando nessuna rientra nella fascia.

### Component tests

Guida ai comandi: [COMANDI_COMPONENT_TESTS.md](backend/tests/test_guides/COMANDI_COMPONENT_TESTS.md).

Windows:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

Linux/macOS:
```sh
bash backend/tests/run_component_tests.sh
```

Sono eseguite le quattro suite esistenti: Catalogo 16, Giocatori 23, Collezione 35, Incontri 54 richieste. Il servizio e MySQL sono reali; gli altri servizi restano stub dove previsto. I token sono firmati offline con **una coppia RSA separata**, non accettata dal backend ordinario. Non viene disattivata l'autorizzazione. Il token dura due ore: rigenerarlo con `make-secrets.ps1` prima di riprendere le prove.

#### Esecuzione manuale di un singolo componente

Questa procedura esegue **solo una** delle quattro suite, invece del runner completo descritto sopra. Nei quattro comandi sostituire `catalog` con lo stesso nome di componente: `players`, `collection` oppure `encounters`.


docker compose -f backend/compose.catalog.yaml --profile tests build
docker compose -f backend/compose.catalog.yaml up -d --wait --wait-timeout 240
docker compose -f backend/compose.catalog.yaml --profile tests run --rm --no-deps runner
docker compose -f backend/compose.catalog.yaml down

In ordine, i comandi costruiscono il runner, avviano il componente e il suo
database, eseguono la suite e infine fermano lo stack.

In alternativa, per eseguire manualmente un componente tramite Bruno GUI, aprire `backend/tests/bruno`, scegliere l'ambiente del componente e impostare `accessToken` con il contenuto di `backend/secrets/component-token`, poi eseguire soltanto la sua cartella. Configurare anche il CA bundle nelle preferenze TLS di Bruno: nessuna verifica TLS va disattivata.

### Integration tests

Guida ai comandi: [COMANDI_INTEGRATION_TESTS.md](backend/tests/test_guides/COMANDI_INTEGRATION_TESTS.md).

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
```

Linux/macOS:
```sh
bash backend/tests/run_integration.sh
```

Per mantenere l'ambiente, aggiungere `-KeepRunning` al comando PowerShell oppure `--keep-running` al comando Bash.

Il coordinatore prepara una credenziale amministrativa casuale di fixture, esegue le richieste esistenti, arresta davvero Giocatori per il guasto e verifica recupero/persistenza. Il runner effettua il login e rinnova il token prima di ogni fase. I servizi e i database sono reali. L'account admin di fixture non viene creato dall'avvio ordinario del progetto.
Per eseguire la prima fase dalla GUI, preparare un ambiente vuoto seguendo la [procedura manuale](backend/tests/test_guides/COMANDI_INTEGRATION_TESTS.md), fare login come `security-admin` con la password nel secret `test-admin-password` e impostare `accessToken` nell'ambiente `integration`. La preparazione crea anche esplicitamente `integration-player` e la sua collezione iniziale. I token durano cinque minuti. Le fasi guasto/recupero richiedono gli arresti coordinati dallo script.`KeepRunning` conserva lo stato finale di una suite gia eseguita: serve aispezionare gli esiti; per ripetere la suite completa ripartire dallo script.

### Attacchi e controlli di accesso con Bruno

Guida ai comandi: [COMANDI_SECURITY_TESTS.md](backend/tests/test_guides/COMANDI_SECURITY_TESTS.md).

Windows:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1
```

Linux/macOS:
```sh
bash backend/tests/run_security_tests.sh
```

Per mantenere l'ambiente, aggiungere `-KeepRunning` al comando PowerShell oppure `--keep-running` al comando Bash.

La cartella `security` contiene 28 richieste, incluse policy password e protezione dei JPEG: registrazione/login, proprietario, token assente/falsificato/scaduto, scope insufficiente, password errata,
NaN/Infinity, controlli nel testo, campi duplicati, body eccessivo e tentativo di assegnarsi il ruolo admin. Il token scaduto ha una firma valida, generata solo per questa prova. L'ambiente e su `https://localhost:5400` con MySQL temporanei. L'export Postman e [security.postman_collection.json](docs/tests/security.postman_collection.json).
Dopo la suite di sicurezza mantenuta con `-KeepRunning`, si puo verificare la scelta decentralizzata arrestando davvero Auth e ripristinandolo al termine:

Windows:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1 -KeepRunning
.\.venv-tests\Scripts\python.exe backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down
```

Linux/macOS:
```sh
bash backend/tests/run_security_tests.sh --keep-running
.venv-tests/bin/python backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down
```

Dopo i test di integrazione con `-KeepRunning`, il controllo sui database verifica TLS, autenticazione, UID non root e cifratura dei record senza stamparne i contenuti:

Windows:
```powershell
.\.venv-tests\Scripts\python.exe backend/tests/verify-storage.py --project monster-tamers-integration
```

Linux/macOS:
```sh
.venv-tests/bin/python backend/tests/verify-storage.py --project monster-tamers-integration
```

### Load tests

Guida ai comandi e all'interpretazione dei risultati: [LOAD_TESTS.md](backend/tests/test_guides/LOAD_TESTS.md).

Windows:
```powershell
New-Item -ItemType Directory -Force backend/tests/load/results | Out-Null
```

Linux/macOS:
```sh
mkdir -p backend/tests/load/results
```

Avviare Locust con Docker Compose:

docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
```

Il preparatore crea 30 account reali, profili, collezioni e squadre attraverso il Gateway. Le fixture contengono solo username e ID. Le password dei singoli account sono derivate con HMAC da un secret montato solo in preparatore e Locust: non sono scritte nel JSON delle fixture o nel repository. Ogni utente Locust fa il proprio login e riusa il proprio JWT. Prima della scadenza effettua un nuovo password grant. Gli incontri pendenti sono ripresi con lo stesso identificativo, conservando la chiave della richiesta fino al completamento.

Aprire **http://localhost:8089** e premere Start: 5, poi 10, poi 30 giocatori, un minuto per fase. Le API di gioco sono HTTPS; la UI locale di Locust e HTTP. Solo in questo ambiente il limite Auth e 120 richieste/minuto, per consentire preparazione e login dei 30 account. Il Gateway della prova usa la porta 5301.

Dopo il test: esportare i report e arrestare l’ambiente

```sh
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Esportare i report prima di eliminare i volumi di test.

### Analisi automatica locale e CI

Windows:
```powershell
.\.venv-tests\Scripts\python.exe -m pip install -r backend/tests/requirements-security.txt
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --code
.\.venv-tests\Scripts\python.exe scripts/security-checks.py --images
```

Linux/macOS:
```sh
.venv-tests/bin/python -m pip install -r backend/tests/requirements-security.txt
.venv-tests/bin/python scripts/security-checks.py --code
.venv-tests/bin/python scripts/security-checks.py --images
```

I report JSON/testo sono generati in `security-reports/` e non sono versionati. Il primo comando di analisi copre tutti i servizi e il frontend; il secondo costruisce le immagini e blocca l'esito su ogni HIGH/CRITICAL rilevata, anche senza fix. In GitHub Actions i report sono conservati come artifact anche se un job fallisce.

Con un account Docker gratuito si puo confrontare una stessa immagine anche con Scout:

```sh
docker scout cves --only-severity critical,high monster-tamers-mysql:8.4.13
docker scout recommendations monster-tamers-mysql:8.4.13
```

Trivy è il gate automatico; Scout usa un database distinto e richiede autenticazione Docker. Nessun esito Scout o GitHub Actions e implicito nel solo avvio del progetto.

## 7. Limiti e scelte documentate

Il modello STRIDE classifica 15 scenari come `Covered` nel perimetro verificato e 3 come `Partial`. I tre scenari parziali riguardano la revoca dei token (T15), la disponibilità del login (T13) e l’integrità dei log (T11).

- La verifica JWT è decentralizzata: niente revoca immediata o refresh token.
- I limiti di login sono locali al processo; distribuzione e difesa volumetrica richiedono controlli aggiuntivi dimensionati su misure reali.
- I log restano nello stdout Docker: un amministratore dell'host puo modificarli.
- Le chiavi sono secret file locali, senza KMS: proteggere PC, backup e directory dei segreti.
- La consistenza degli incontri e recuperabile: durante `pending` alcuni effetti possono
  essere gia visibili; ricevute e snapshot evitano duplicazioni nei tentativi successivi.
- [THREAT_MODEL.md](THREAT_MODEL.md) elenca minacce STRIDE, controlli, test e rischi residui.

## 8. Verifiche eseguite

Esecuzione completa in ambienti di prova separati dal gioco:

| Suite | Esito |
|---|---|
| Unit test pytest | 464 casi superati |
| Componenti Bruno | 123 richieste superate: Catalogo 11, Giocatori 23, Collezione 35, Incontri 54 |
| Integrazione Bruno | 94 richieste superate: flusso 70, guasto 5, recupero 10, persistenza 9 |
| Sicurezza API Bruno | 28 richieste superate |

I test e i generatori hanno commenti semplici; tutti i comandi aggiornati sono in
[ESITO_TEST.md](backend/tests/test_guides/ESITO_TEST.md).
Le prove API non sostituiscono la checklist visiva di login, colori e card.
Locust e le scansioni complete delle immagini non sono stati rieseguiti in questa
sessione; gli esiti sotto riportati rimangono riferiti alla data originale.

Per T14 la verifica locale mirata ha accettato l’indice Git del progetto e l’immagine del Gateway. Ha rifiutato sia un repository temporaneo con un file tracciato sotto `backend/secrets/`, sia un’immagine di prova contenente una chiave privata. La copertura riguarda i file tracciati e i segreti riconoscibili nelle immagini esaminate. Le chiavi sull’host e i backup richiedono protezione separata.

Esiti storici del 22 novembre 2026; dettagli e limiti in
[SECURITY_VERIFICATION.md](docs/SECURITY_VERIFICATION.md).

| Verifica | Esito |
|---|---|
| pytest | 392 casi superati nella verifica documentata del 22 novembre |
| Bruno componenti | 128 richieste superate |
| Bruno integrazione | 92 richieste superate, incluso guasto reale e recupero |
| Bruno sicurezza | 16 richieste superate |
| Locust 5/10/30 utenti | Tre minuti, nessun errore nella prova aggiornata |
| Database e TLS | Cifratura, autenticazione, verifica hostname e UID verificati |
| Verifica decentralizzata | Quattro richieste protette riuscite con Auth fermo |
| Analisi statica e dipendenze | Gate locali superati |
| Trivy immagini | 15 immagini, zero HIGH/CRITICAL rilevate |

Le esecuzioni GitHub Actions avverranno quando il workflow sara presente in un
repository GitHub. I risultati elencati sono quelli eseguiti localmente.
