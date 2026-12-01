# Load test con Locust

Questa guida descrive come avviare, osservare e chiudere il test di carico. Eseguire i comandi dalla cartella principale `lab_project`; sono riportate le procedure per PowerShell su Windows e Bash su Linux.


## Scopo e perimetro

Locust simula giocatori che usano le API REST pubbliche attraverso l'API Gateway. Durante il carico non invia richieste direttamente ai microservizi o ai database. Il frontend non parte.

Ogni giocatore simulato usa un player ID distinto e ripete lo stesso ciclo: legge collezione, catalogo e team; avvia un incontro; se l'incontro è ancora pendente ne richiede la risoluzione; legge lo storico e il profilo. Ogni ciclo completato usa un nuovo `request_id`, così crea un incontro distinto invece di ripetere una richiesta idempotente già eseguita. Se la risposta è incerta, Locust conserva lo stesso `request_id` o `encounter_id` e non avvia un altro incontro finché quello corrente non risulta completato. Tra un ciclo e l'altro Locust attende da 1 a 3 secondi.

La configurazione personalizzata `FiveTenThirtyShape` gestisce automaticamente tre fasi consecutive:

| Intervallo dall'avvio | Utenti simultanei | Velocità di avvio |
|---|---:|---:|
| 0–60 secondi | 5 | 1 utente/secondo |
| 60–120 secondi | 10 | 1 utente/secondo |
| 120–180 secondi | 30 | 2 utenti/secondo |

Gli utenti rimangono attivi passando da una fase alla successiva; il profilo usa quindi 30 giocatori distinti complessivi. Dopo 180 secondi Locust termina il test.


## Autenticazione e fixture

Ogni utente fa login con il proprio account e usa solo i propri progressi.
Prima della scadenza del JWT fa un nuovo password grant. Un incontro pendente
viene ripreso con lo stesso ID, senza perdere la chiave di una risposta incerta.
Le password sono derivate con HMAC dalla chiave `load-password-key`, montata
soltanto in preparatore e Locust. Il JSON contiene username e player ID, senza
password o token. Il limite di login e 120/minuto solo per questo ambiente.
Su Drive avviare dalla copia locale indicata nel README principale.


## File coinvolti

- `locustfile.py` definisce il ciclo applicativo e le fasi 5, 10 e 30.
- `prepare_players.py` crea 30 giocatori usa-e-getta tramite i servizi: registra account e fa login OAuth2 attraverso il Gateway, poi salva la squadra con il JWT del singolo giocatore. Non esegue SQL.
- `Dockerfile` costruisce il container temporaneo di preparazione.
- `Dockerfile.locust` costruisce il container Locust e include lo scenario nell'immagine.
- `backend/compose.load.yaml` aggiunge i servizi di preparazione e Locust e usa database temporanei separati da quelli del prototipo.
- I volumi Docker `load-fixtures` e `load-results` condividono rispettivamente gli ID di prova e i report.


## Requisiti

- Docker Desktop avviato con motore Linux.
- Docker Compose 2.24.4 o successivo, necessario per `!reset` e `!override`.
- Connessione Internet al primo avvio per scaricare l'immagine Locust e costruire le immagini del progetto.


## Esecuzione completa

I comandi usano un progetto Compose separato chiamato `monster-tamers-load`.

Eseguire i comandi dalla root di `lab_project`.
Richiesto Docker Desktop avviato.

Su windows

```powershell
.\scripts\make-secrets.ps1
```

Locust e il preparatore verificano TLS usando il bundle montato da Compose;
nessun certificato viene ignorato o disabilitato.

1. Rimuovere un'eventuale esecuzione precedente del solo ambiente di carico e i suoi volumi temporanei:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
   ```

   Questo elimina i database usa-e-getta e i report/fixture associati al progetto `monster-tamers-load`. Non rimuove i container, i volumi persistenti o i dati del progetto ordinario `monster-tamers-prototype`.

2. Costruire e avviare lo stack isolato:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
   ```

   Compose avvia i cinque MySQL temporanei, i microservizi, il Gateway e `prepare-load`. Il preparatore crea i 30 profili, le relative collezioni e i team; alla fine scrive gli ID in `/fixtures/players.json`. Locust parte soltanto se `prepare-load` termina con codice 0 e legge quel file dal volume condiviso.

3. Verificare lo stato e il completamento della preparazione:

   ```powershell
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
   docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
   ```

   Il log del preparatore deve riportare `Prepared 30 players` e il container deve risultare `Exited (0)`. Il container Locust deve essere `Up`; il servizio `api-gateway` e i servizi applicativi devono essere healthy.

Su linux

Generare i secrets al primo avvio, quindi rimuovere una precedente esecuzione dell'ambiente di carico e i suoi volumi temporanei:

```bash
bash scripts/make-secrets.sh
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Costruire e avviare lo stack isolato:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load up --build -d
```

Compose avvia i cinque MySQL temporanei, i microservizi, il Gateway e
`prepare-load`. Il preparatore crea 30 profili, le collezioni e i team; Locust
parte solo se la preparazione termina con codice 0. Controllare lo stato e i log:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load ps -a
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color prepare-load
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load logs --no-color locust
```

Il log del preparatore deve riportare `Prepared 30 players` e il container deve
risultare `Exited (0)`. Locust deve essere `Up`; Gateway e servizi applicativi
devono essere healthy. Aprire quindi `http://localhost:8089` e premere **Start**.


## Esecuzione dalla pagina Locust

Aprire [http://localhost:8089](http://localhost:8089). La porta è pubblicata solo su `127.0.0.1`.

Premere **Start** per avviare il profilo. I campi per inserire manualmente il numero di utenti e lo spawn rate risultano disabilitati perché la forma `FiveTenThirtyShape` li imposta automaticamente. Non occorre avviare tre prove separate: la stessa esecuzione passa da 5 a 10 e poi a 30 utenti.

È possibile osservare anche l'API Gateway del test su [https://localhost:5301](https://localhost:5301). Locust, invece, lo raggiunge sulla rete Docker all'indirizzo `https://api-gateway:8000`.


## Lettura dei risultati

- **Users:** utenti simulati attivi in quel momento. Il grafico deve mostrare le fasi 5, 10 e 30.
- **RPS (requests per second):** numero aggregato di richieste HTTP inviate al secondo da tutti gli utenti. Ogni ciclo contiene più richieste, quindi RPS è normalmente maggiore del numero di utenti.
- **Requests:** conteggio delle richieste per endpoint e totale. Permette di confrontare il volume prodotto nelle diverse fasi.
- **Failures:** richieste con status inatteso, risposta non JSON, errore di connessione o risultato di gioco non completato/non coerente. Un `202 pending` è una risposta HTTP prevista, ma Locust la registra come ciclo incompleto (failure applicativa), conserva l'ID e ritenta lo stesso incontro. Perciò un valore maggiore di zero può indicare sia un guasto sia incontri ancora pendenti; controllare la tabella Failures e i log dei servizi.
- **Response time:** tempo impiegato dalle richieste. La mediana descrive la richiesta centrale; i percentili, come p95 e p99, mostrano quanto attendono rispettivamente il 95% e il 99% delle richieste. La media può essere influenzata da poche richieste molto lente.

Per confrontare le fasi, osservare insieme numero di utenti, RPS, fallimenti e percentili di risposta, aspettando che il carico della fase si stabilizzi. L'aumento di RPS indica più richieste elaborate, ma da solo non dimostra che il servizio risponda rapidamente o senza errori. I risultati dipendono dalla macchina che esegue Docker e non costituiscono una misura universale della capacità del sistema.


## Salvare i report

Al termine dell'esecuzione, copiare i report dal volume Docker prima di rimuovere lo stack:

```powershell
New-Item -ItemType Directory -Force backend/tests/load/results | Out-Null
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```

La cartella `backend/tests/load/results/` contiene `report.html` e i file CSV `locust_*.csv`. Aprire `report.html` nel browser per consultare riepilogo, grafici e dettagli delle richieste. I risultati sono file generati e la cartella è esclusa dal repository.

Su Linux, dalla root di `lab_project`:

```bash
mkdir -p backend/tests/load/results
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load cp locust:/results/. backend/tests/load/results/
```


## Arresto e nuova esecuzione

Dopo aver salvato i report, fermare e rimuovere lo stack e i suoi dati temporanei:

```powershell
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Su Linux, usare lo stesso comando:

```bash
docker compose -p monster-tamers-load -f backend/docker-compose.yml -f backend/compose.load.yaml --profile load down --volumes --remove-orphans
```

Per eseguire di nuovo il test da zero, seguire di nuovo i comandi di avvio del
proprio sistema operativo. Il reset è necessario perché la preparazione ricrea
gli stessi ID di test e deve trovare database puliti.


## Diagnostica rapida

- Se Locust non parte, controllare prima `prepare-load`: un codice diverso da 0 impedisce l'avvio del servizio Locust.
- Se la preparazione non crea i giocatori, controllare la raggiungibilità del Gateway e dei servizi e leggere i log con `docker compose ... logs --no-color prepare-load`.
- Se Locust non trova `players.json`, verificare che la preparazione sia terminata correttamente e che i due servizi condividano il volume `load-fixtures`.
- Se l'interfaccia mostra ancora zero utenti, premere **Start**. Il container Locust può essere avviato ma lo scenario non inizia finché non parte la prova dalla sua interfaccia.
- Se una porta è occupata, chiudere l'altro container che la pubblica oppure liberare la porta `8089` o `5301`, quindi ricreare lo stack di carico.

s
