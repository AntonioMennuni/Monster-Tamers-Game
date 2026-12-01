# Comandi e procedura dei test di componente

Eseguire i comandi dalla cartella principale `lab_project`; la guida include le procedure PowerShell per Windows e Bash per Linux.

Questa guida descrive i test di componente eseguiti con Bruno. Per gli unit test
consultare [COMANDI_UNIT_TESTS.md](COMANDI_UNIT_TESTS.md); per i test di integrazione dei
servizi reali tramite Gateway consultare [COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md).

## Esecuzione completa

Eseguire i comandi dalla root di `lab_project`.
Richiesto Docker Desktop avviato.

Su windows:

Generare i secrets al primo avvio e avviare il runner PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
```

Su linux:

Generare i secrets al primo avvio e avviare il runner Bash:

```bash
bash scripts/make-secrets.sh
bash backend/tests/run_component_tests.sh
```

I runner eseguono gli stessi quattro componenti e usano gli stessi ambienti Docker.
Leggono automaticamente il token offline dai secrets. Il token è firmato con una
chiave di prova distinta: i servizi di produzione non lo accettano. Auth non viene
avviato; ogni componente verifica localmente la firma, come in produzione. Il token
scade dopo due ore: per rigenerarlo, rieseguire lo script dei secrets relativo al
proprio sistema operativo.


## Uso della GUI Bruno

Nella GUI Bruno impostare la variabile **accessToken** dell'ambiente selezionato con il contenuto di `backend/secrets/component-token` (una sola riga).
Non aggiungere `Bearer` al valore: le richieste lo aggiungono già. Tenere il token solo nell'ambiente locale, senza salvarlo nel repository o negli screenshot.
Importare in Bruno il bundle `backend/secrets/ca-bundle.pem` come CA attendibile nelle impostazioni, mantenendo attiva la verifica TLS.


## 1. Preparazione dei componenti

Avviare Docker Desktop con motore Linux. Verificare:

```powershell
docker version
```

Devono comparire Client e Server. Il backend normale e il frontend non sono
necessari per questi test e possono restare avviati: progetti, nomi, porte e
database dei componenti sono separati. Nessun comando qui modifica i dati del
backend normale.

Prima del primo test, generare i certificati dal root del progetto e fidarsi
dei certificati self-signed necessari alle richieste manuali PowerShell:

```powershell
.\scripts\make-secrets.ps1
Get-ChildItem .\backend\secrets -Filter server.crt -Recurse | ForEach-Object {
  Import-Certificate -FilePath $_.FullName -CertStoreLocation Cert:\CurrentUser\Root
}
```

La generazione si esegue una sola volta. La seconda istruzione importa i
certificati pubblici nel profilo Windows corrente; Bruno CLI nel container
usa direttamente il bundle CA montato da Compose.

| Componente | File Compose | Servizio reale | Stub controllabile |
|---|---|---|---|
| Catalogo | `backend/compose.catalog.yaml` | `https://localhost:5101` | Nessuno |
| Giocatori | `backend/compose.players.yaml` | `https://localhost:5103` | Nessuno |
| Collezione | `backend/compose.collection.yaml` | `https://localhost:5102` | `https://localhost:5202` |
| Incontri | `backend/compose.encounters.yaml` | `https://localhost:5104` | `https://localhost:5204` |

Ogni ambiente avvia il solo microservizio da provare e il suo MySQL di prova.
Per Collezione lo stub sostituisce Catalogo; per Incontri sostituisce Catalogo,
Collezione e Giocatori. Il database proprio Ã¨ considerato parte del componente:
Ã¨ reale, dedicato e temporaneo (`tmpfs`), senza volumi del backend normale.
Non vengono avviati Gateway o altri microservizi applicativi reali.


## 2. Costruzione del runner Bruno (una volta)

Il runner contiene Bruno CLI 4.3.0, i certificati CA di sistema e le stesse richieste YAML apribili nella GUI.
Non Ã¨ necessario installare Node o Bruno CLI sul computer per questa modalitÃ .

```powershell
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

Le richieste sono incluse nell'immagine, senza bind mount della cartella Google
Drive. Dopo una modifica ai file della collezione, ripetere questa build.


## 3. Catalogo

```powershell
docker compose -f backend/compose.catalog.yaml up --build -d --wait --wait-timeout 180
docker compose -f backend/compose.catalog.yaml ps
Invoke-RestMethod https://localhost:5101/health
docker compose -f backend/compose.catalog.yaml --profile tests run --rm runner
$LASTEXITCODE
```

Attese: servizio e database `healthy`, health `status: ok`, 11 richieste Bruno
con esito positivo e codice finale `0`. Si verificano 40 mostri (22/12/6), filtro
rarità, nomi e metadati dei club, JPEG di tutte e tre le rarità ed errori 400/404. Le richieste usano le route canoniche
`/monsters`, `/monsters/{monster_id}` e `/monsters/{monster_id}/image`.
La matrice di ruoli per utenti, US-06 e US-14 è verificata dagli unit test di
sicurezza in `backend/tests/unit/test_security.py`.

Arresto del solo ambiente Catalogo:

```powershell
docker compose -f backend/compose.catalog.yaml down
```


## 4. Giocatori

```powershell
docker compose -f backend/compose.players.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5103/health
docker compose -f backend/compose.players.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.players.yaml down
```

Attese: 23 richieste positive, codice finale `0`. Si crea un giocatore di prova
con ID nuovo a ogni esecuzione; si verificano 50/25/0 XP, ripetizioni e conflitti,
attraversamento 125 -> 175 XP, seconda soglia a 300 e totale XP non consumato.
Il servizio restituisce le soglie attraversate e non conserva stato di consegna
del premio. Input e risorse non validi producono 400/404/409.
Si ripete anche un evento passato dopo altri accrediti: la risposta conserva
175 XP e la soglia `[150]`, mentre il profilo attuale rimane a 300 XP.


## 5. Collezione con Catalogo stub

```powershell
docker compose -f backend/compose.collection.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5102/health
Invoke-RestMethod https://localhost:5202/health
docker compose -f backend/compose.collection.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.collection.yaml down
```

Attese: 38 richieste positive, codice finale `0`. La suite controlla anche che
due upgrade siano applicati con una sola richiesta e che un retry non li duplichi.
Lo stub contiene esattamente
tre comuni con tutte le statistiche a 100: l'assegnazione iniziale deve dare
quei tre mostri distinti. Si verificano idempotenza, chiamate effettive al
catalogo, premio senza duplicati, incremento +10, ripetizione senza raddoppio,
massimali, input invalidi, errori/dati non JSON/timeout del catalogo.

Il contratto attuale di Collezione converte anche il timeout di Catalogo in
`502 catalog_unavailable`; non si attende 504 per questo specifico servizio.


## 6. Incontri con dipendenze stub

```powershell
docker compose -f backend/compose.encounters.yaml up --build -d --wait --wait-timeout 180
Invoke-RestMethod https://localhost:5104/health
Invoke-RestMethod https://localhost:5204/health
docker compose -f backend/compose.encounters.yaml --profile tests run --rm runner
$LASTEXITCODE
docker compose -f backend/compose.encounters.yaml down
```

Attese: 54 richieste positive, codice finale `0`. Gli avversari controllati
rendono verificabili vittoria, pareggio e sconfitta senza dipendere dal caso.
Si controllano squadra, proprietÃ , punteggi, XP e comandi di potenziamento,
storico/snapshot, ripetizioni, premi e catalogo completo. Lo stub registra quali
chiamate riceve e permette di asserire anche contenuto e numero delle chiamate.

Per il recupero viene persa la risposta DOPO una consegna simulata. L'incontro
deve risultare `202 pending`; un altro incontro e modifiche alla squadra devono
essere rifiutati con 409. `/resolve` deve completare lo stesso risultato senza
nuova scelta del premio o doppio effetto e senza inviare una conferma a Giocatori.
I timeout preliminari producono 504; gli errori della dipendenza producono 502.


## 7. Come eseguire gli stessi casi nella GUI Bruno 4

1. Aprire la collezione esistente nella cartella `backend/tests/bruno`.
2. Avviare il Compose del componente interessato con il comando `up` precedente.
3. Selezionare l'ambiente `catalog-component`, `players-component`,
   `collection-component` oppure `encounters-component`.
4. Impostare `accessToken` come indicato sopra; eseguire l'intera cartella omonima nel Runner, nell'ordine numerico dei file.
5. Tutte le richieste e asserzioni devono risultare verdi.
6. Arrestare il Compose del componente con il relativo comando `down`.

I file sono tutti YAML OpenCollection, come nelle slide; non sono mescolati con
`.bru`. Gli ambienti `*-docker` sono riservati al runner nel container e usano
nomi DNS interni; quelli `*-component` usano localhost per la GUI sul computer.

La prima richiesta inizializza le variabili runtime del nuovo giocatore.
Per ripetere una singola richiesta che usa `playerId`, `ownedId` o `encounterId`,
eseguire prima le richieste di preparazione che valorizzano quelle variabili.
Le richieste di guasto e ripristino dello stub sono parte della sequenza.


## 8. Controllare lo stub manualmente

Con il Compose Incontri avviato:

```powershell
Invoke-RestMethod https://localhost:5204/__calls | ConvertTo-Json -Depth 12
Invoke-RestMethod https://localhost:5204/__state | ConvertTo-Json -Depth 12
```

`/__calls` mostra metodo, percorso e body ricevuti dal servizio; `__state`
mostra gli effetti simulati. Per azzerare e impostare un errore deliberato:

```powershell
Invoke-RestMethod https://localhost:5204/__reset -Method Post
$faultBody = @{fault = @{target = 'catalog'; mode = 'error'}} | ConvertTo-Json -Depth 4
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body $faultBody
```

Per ripristinare le risposte normali:

```powershell
Invoke-RestMethod https://localhost:5204/__configure -Method Post -ContentType application/json -Body '{"fault":null}'
```

Per Collezione usare la porta 5202. Non azzerare lo stub durante una sequenza
giÃ  in corso; per ripartire in modo coerente rieseguire la cartella dall'inizio.


## 9. Se una richiesta Ã¨ rossa

Leggere il nome del caso e il confronto atteso/ottenuto. Gli HTTP 400/404/409,
502/504 e 202 deliberati sono successi quando sono quelli previsti dal caso.
`$LASTEXITCODE` deve essere 0; un valore diverso segnala un errore della suite.

Esempio per leggere i log di Incontri e del suo stub:

```powershell
docker compose -f backend/compose.encounters.yaml logs --tail 100 service dependencies database
```

Per Catalogo o Giocatori omettere `dependencies`. Se una porta Ã¨ occupata,
controllare `docker ps` prima di avviare un secondo ambiente sulla stessa porta.
I database di prova vengono eliminati arrestando/rimuovendo il progetto di test:
non sono necessari `down -v` o reset dei volumi del backend normale.


## Esportazione e manutenzione

`docs/tests/component.postman_collection.json` Ã¨ l'export compatibile Postman
delle stesse richieste e attese; le esecuzioni di riferimento avvengono in Bruno.
`backend/tests/generate_bruno.py` mantiene YAML ed export allineati: non Ã¨
necessario eseguirlo per usare la collezione.

I commenti negli unit test spiegano dati iniziali, regola verificata e risultato
atteso. Nei file YAML ogni richiesta indica lo scopo, il destinatario (servizio
reale o stub) e lo stato HTTP previsto; i commenti JavaScript spiegano i confronti
e le variabili salvate per i casi successivi. Nell'export Postman le stesse
spiegazioni si trovano nella descrizione della richiesta e negli script.
Il generatore conserva queste annotazioni anche quando si rigenerano i file.

```powershell
# Solo se si modificano le definizioni dei casi nel generatore:
python -B backend/tests/generate_bruno.py
docker compose -f backend/compose.catalog.yaml --profile tests build runner
```

L'esito effettivamente osservato viene registrato in `docs/tests/ESITI_Bruno_CLI.md`.

Per verificare TLS esplicitamente mentre un componente Ã¨ avviato, eseguire
questo controllo dal root del progetto, scegliendo l'URL del servizio attivo:

```powershell
python backend/tests/tls_probe.py https://localhost:5101/health --ca backend/secrets/ca-bundle.pem
```

Il controllo verifica che il certificato fidato funzioni, poi si aspetta il
rifiuto con CA assente e con nome host non corrispondente. Per gli altri
componenti usare la porta `5102`, `5103` o `5104`.

