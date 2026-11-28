# Test di integrazione: comandi e risultati attesi

Eseguire i comandi PowerShell dalla cartella principale `lab_project`.
Servono Docker Desktop con motore Linux e Docker Compose 2.24.4 o successivo.
Bruno CLI viene eseguito nel container; Python e Bruno sul computer non servono per l'esecuzione automatica.

Dal root del progetto, prima del primo avvio, generare i certificati. Per i comandi PowerShell manuali, importare il certificato Gateway nel profilo Windows. Su Linux, i comandi manuali usano il bundle CA esplicitamente. Il runner Bruno riceve invece il bundle CA da Compose su entrambi i sistemi:

```powershell
.\scripts\make-secrets.ps1
Import-Certificate -FilePath .\backend\secrets\gateway\server.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Su Linux, dalla root di `lab_project`:

```bash
bash scripts/make-secrets.sh
```

Non serve installare il certificato nel trust store di Linux per eseguire il
runner automatico: Compose monta `backend/secrets/ca-bundle.pem` nel container
e configura Bruno per usarlo. Per una richiesta manuale al Gateway con `curl`,
indicare il bundle CA così da verificare certificato e hostname senza disattivare
la verifica TLS:

```bash
curl --cacert backend/secrets/ca-bundle.pem https://localhost:5300/health
```

Se si usa la GUI di Bruno su Linux, configurare
`backend/secrets/ca-bundle.pem` come CA attendibile nelle impostazioni TLS di
Bruno; non è necessario importarlo globalmente nel sistema operativo.

## Autenticazione reale

Lo script crea un amministratore tecnico dalla CLI di Auth, usando la password casuale nel secret `test-admin-password`. Preparatore e runner fanno login HTTPS reale; ogni fase riceve un token fresco. Il ruolo amministrativo serve a creare fixture e osservare i quattro giocatori di prova, non è assegnabile dalla registrazione.


## Cosa viene verificato

Sono avviati Gateway, Auth, Catalogo, Collezione, Giocatori e Incontri reali, con i cinque database MySQL reali. Ogni richiesta di verifica entra dal Gateway su `https://localhost:5300`. Il frontend non serve per questa prova delle API.

Il progetto Docker `monster-tamers-integration` combina il Compose principale
con `backend/compose.integration.yaml`: usa il codice e i collegamenti del progetto, con porta e database temporanei dedicati. I cinque database MySQL mantengono le proprie reti dati private. Non vengono usati stub, volumi o container del progetto `monster-tamers-prototype`.

L'approccio segue il sistema completo attraverso il Gateway,
riuso delle richieste e preparazione dei dati.
Le attese pubbliche del Catalogo sono riusate dal generatore dei componenti.
Il Gateway del progetto aggiunge `/api/v1/catalog` e non espone le API interne:
le richieste riservate o rivolte allo stub rimangono nei test di componente.


## Esecuzione completa

Eseguire i comandi dalla root di `lab_project`.
Richiesto Docker Desktop avviato.

Su windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
```

`Bypass` riguarda soltanto questo processo PowerShell e permette di eseguire lo script locale; non modifica le impostazioni permanenti del computer.

Su Linux:

```bash
bash scripts/make-secrets.sh  # solo al primo avvio, se i secrets non esistono
bash backend/tests/run_integration.sh
```

Lo script costruisce le immagini, avvia l'ambiente, prepara i giocatori e lancia le quattro fasi Bruno nell'ordine. Al termine deve stampare
`Tutte le fasi di integrazione sono superate.` e il codice deve essere `0`.
Una richiesta o un controllo fallito interrompe l'esecuzione con codice diverso da zero. L'ambiente di integrazione viene rimosso anche se la prova fallisce; in quel caso vengono mostrati i log di Gateway, Incontri e Giocatori.

Per conservare l'ambiente dopo una prova riuscita:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1 -KeepRunning
```

Con Bash, aggiungere `--keep-running`:

```bash
bash backend/tests/run_integration.sh --keep-running
```


## Fasi della suite e dati di prova

Lo script esegue queste quattro cartelle Bruno **in sequenza**. Ogni cartella
contiene richieste numerate: l'ordine è significativo perché alcune richieste
usano dati creati o salvati dalle richieste precedenti.

| Cartella Bruno (sotto `backend/tests/bruno/`) | Cosa verifica |
|---|---|
| `integration/01-flusso` | Flusso normale: catalogo Club edition e immagini JPEG, errori propagati, squadre e incontri base, poi vittorie 1v1/2v2/3v3, XP, premi, richieste ripetute, storico e paginazione. Include il caso di catalogo completo, in cui il premio risulta `exhausted` e non si aggiunge un duplicato. |
| `integration/02-guasto` | Simula l'arresto del vero servizio Giocatori dopo la lettura del profilo. Incontri salva il risultato e Collezione applica l'incremento, ma l'accredito XP fallisce: la richiesta restituisce HTTP `202` e lo stato resta `pending`; la lettura del profilo attraverso il Gateway restituisce `502`. |
| `integration/03-recupero` | Riavvia Giocatori e verifica che nuove squadre e incontri siano bloccati con `409` finché `/resolve` non completa lo stesso incontro. Controlla 150 XP, un solo premio e nessun incremento duplicato. |
| `integration/04-persistenza` | Riavvia Giocatori, Collezione e Incontri e verifica che profili, collezioni e storico siano ancora leggibili dai rispettivi database. |

### Giocatori di prova preparati prima delle fasi

Prima di `01-flusso`, lo script esegue il servizio temporaneo `prepare`, che
lancia `backend/tests/integration/prepare.py`. Questo programma crea quattro
giocatori tramite le API interne reali, senza scrivere direttamente nei
database. `integration-player` riceve i tre mostri comuni iniziali. Gli altri
tre ricevono XP iniziali e mostri epici di fixture: servono a rendere certi i
casi di vittoria, premio, recupero e catalogo esaurito. Questi valori iniziali
sono dati preparati per i test, non XP ottenuti da incontri.

Gli avversari continuano a essere estratti casualmente dal catalogo reale. Per
gli incontri base l'esito può quindi variare; le verifiche ricalcolano punteggi,
esito, XP e incrementi usando gli snapshot ricevuti. Nei casi che richiedono una
vittoria certa, `prepare.py` potenzia gli epici finché il punteggio della squadra
supera quello iniziale di qualsiasi squadra avversaria possibile. Il catalogo, il
codice del gioco e i database non vengono modificati via SQL.

Gli XP iniziali sono 0 per `integration-player`, 125 per `integration-winner`
e `integration-full`, e 100 per `integration-recovery`. La tabella mostra lo
**stato atteso dopo tutte e quattro le fasi**, non lo stato iniziale né quello
dopo una singola cartella.

| Giocatore | Stato finale atteso dopo l'intera suite |
|---|---|
| `integration-player` | 0 XP; tre mostri comuni iniziali. Usato per il flusso base. |
| `integration-winner` | 325 XP; prossima soglia a 450 XP; quattro incontri; otto mostri: tre iniziali, tre epici di fixture e due premi. |
| `integration-full` | 175 XP; un incontro; 40 mostri distinti. La soglia di 150 XP risulta `exhausted` in Incontri perché il giocatore possiede già tutto il catalogo. |
| `integration-recovery` | 150 XP; un incontro completato; cinque mostri: tre iniziali, un epico di fixture e un premio. Il caso include il recupero dopo l'accredito XP fallito. |

Giocatori restituisce a Incontri le soglie attraversate tramite
`reward_thresholds`, ma non conserva lo stato dei premi. La suite verifica scelta
e stato del premio nelle risposte e nello storico di Incontri, poi controlla la
consegna rileggendo la collezione.


## Avvio manuale e Bruno GUI

Questa variabile raccoglie i parametri comuni: mantenerla nello stesso terminale.

```powershell
$integrationCompose = @('compose', '-p', 'monster-tamers-integration', '-f', 'backend/docker-compose.yml', '-f', 'backend/compose.integration.yaml')

# Ripartire con database di prova nuovi prima di ogni esecuzione completa.
& docker @integrationCompose down
& docker @integrationCompose --profile tests build
& docker @integrationCompose up -d --wait --wait-timeout 240
& docker @integrationCompose ps
# La password passa da stdin e non dagli argomenti del processo.
(Get-Content backend/secrets/test-admin-password -Raw).Trim() | & docker @integrationCompose exec -T auth python manage.py security-admin --role admin --player-id security-admin
if ($LASTEXITCODE -ne 0) { throw 'Provisioning amministrativo fallito' }
& docker @integrationCompose --profile tests run --no-deps --rm prepare

# Login solo per le richieste manuali e per la GUI.
$login = Invoke-RestMethod https://localhost:5300/token -Method Post -ContentType application/x-www-form-urlencoded -Body @{
  grant_type = 'password'
  username = 'security-admin'
  password = (Get-Content backend/secrets/test-admin-password -Raw).Trim()
}
$headers = @{ Authorization = "Bearer $($login.access_token)" }

Invoke-RestMethod https://localhost:5300/health
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner
```

Attese: undici container backend `healthy`, health `status: ok` e giocatore
`integration-winner` a 125 XP. `prepare` e `runner` sono strumenti temporanei,
non ulteriori microservizi del gioco.

In Bruno aprire `backend/tests/bruno`, scegliere l'ambiente **integration** ed
impostare `accessToken` con `$login.access_token` (senza prefisso `Bearer`) ed
eseguire soltanto `integration/01-flusso`, nell'ordine numerico. Tutte le
richieste e le asserzioni devono risultare verdi. La stessa fase via CLI:

```powershell
& docker @integrationCompose --profile tests run --no-deps --rm runner run integration/01-flusso --env integration-docker --bail
$LASTEXITCODE
```

Non eseguire tutta la cartella `integration` in un unico Runner: tra le fasi
servono gli arresti e i riavvii coordinati dallo script. Per provare la sequenza
completa, inclusi guasto e recupero, ricreare l'ambiente ed eseguire lo script.
Ogni fase inizializza le variabili che usa, perche runner diversi non
condividono la memoria delle esecuzioni precedenti.

Con il Gateway attivo, la prova TLS accetta la CA corretta e verifica che un
certificato non fidato e un nome host errato siano rifiutati:

```powershell
python backend/tests/tls_probe.py https://localhost:5300/health --ca backend/secrets/ca-bundle.pem
```

Il controllo dei database non usa password predefinite o argomenti contenenti
credenziali. Dopo una suite mantenuta con `-KeepRunning`:

```powershell
python backend/tests/verify-storage.py --project monster-tamers-integration
```

Verifica connessioni TLS con hostname, rifiuto senza TLS o password, UID non root
e presenza del ciphertext nei campi privati popolati dalla suite. Stampa solo
conteggi, senza record, chiavi o credenziali.

## Come viene applicato il guasto reale

Il Compose di integrazione configura l'intervallo dell'incontro a cinque
secondi, usando le variabili gia presenti nell'applicazione. Lo script avvia la
fase Bruno in background, osserva nei log la lettura del profilo del giocatore
di recupero tramite un evento audit strutturato e ferma Giocatori durante quell'intervallo. Incontri puo cosi
salvare l'esito e applicare l'incremento in Collezione, ma non accreditare XP.

Il controllo `202 pending` fallisce se l'arresto arriva nel momento sbagliato:
non basta che il comando Docker sia riuscito. I test successivi verificano le
conseguenze osservabili attraverso API reali. Non viene simulata la perdita di
una risposta dopo la consegna del premio: quel caso specifico resta coperto
nei test di componente con lo stub controllabile.


## Ispezione e arresto

Con l'ambiente ancora avviato:

```powershell
& docker @integrationCompose logs --tail 100 api-gateway us14-encounters players us06-collection
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/encounters | ConvertTo-Json -Depth 15
Invoke-RestMethod -Headers $headers https://localhost:5300/api/v1/players/integration-winner/collection | ConvertTo-Json -Depth 10

# Rimuove soltanto il progetto di integrazione; i dati temporanei vengono persi.
& docker @integrationCompose down
```

Non serve `down -v`. Una nuova esecuzione completa deve partire da database
nuovi: `prepare.py` rifiuta giocatori che hanno gia XP o incontri della suite.


## File da modificare e rigenerazione

- `generate_integration_bruno.py`: richieste, attese e spiegazioni delle quattro fasi.
- `integration/prepare.py`: sola preparazione dei dati mediante API interne reali.
- `run_integration.ps1` / `run_integration.sh`: costruzione, avvio, sincronizzazione del guasto e pulizia.
- `bruno/integration`: richieste generate, con commenti YAML e JavaScript in italiano.
- `docs/tests/integration.postman_collection.json`: export delle stesse richieste, con descrizioni.

Quando si modificano le definizioni, rigenerare e ricostruire il runner:

```powershell
python -B backend/tests/generate_integration_bruno.py
& docker @integrationCompose --profile tests build runner
```

Gli esiti realmente osservati, distinti da quelli storici, sono registrati in
`docs/tests/ESITI_Bruno_CLI.md`. L'export Postman non e una diversa esecuzione dei test.
