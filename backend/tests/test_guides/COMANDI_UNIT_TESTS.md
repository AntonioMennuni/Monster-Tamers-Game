# Comandi per gli unit test

Eseguire i comandi PowerShell dalla cartella principale `lab_project`.
Questa guida descrive esclusivamente gli unit test eseguiti con pytest. Per i test di componente Bruno consultare [COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md); per i test di integrazione dei servizi reali tramite Gateway consultare [COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md).


## Sicurezza nella suite

Le fixture creano chiavi effimere e token firmati per i test. Le richieste dei
casi di gioco hanno un bearer valido; i casi dedicati rimuovono o alterano il
token per verificare i rifiuti. Sono coperti autenticazione, ruoli, proprieta,
scope, scadenza, input ostili, cifratura, integrita e audit senza segreti.
Non si disabilitano i controlli di sicurezza per far passare i vecchi casi.


## Esecuzione completa

Richiedono Python 3.12 o successivo e pytest. Crea l'ambiente virtuale e installa le dipendenze.

Esegui i comandi dalla cartella principale `lab_project`.
Docker Desktop non serve per questa suite: rete e database sono sostituiti in memoria.

Su windows:

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
```
per la creazione dell'ambiente virtuale e l'installazione dei requirements.

```powershell
& $unitPython -B -m pytest backend/tests/unit -v --tb=line
```
per l'esecuzione di tutti gli unit test.

Su Linux:

```bash
python3 --version  # Python 3.12 o successivo
python3 -m venv .venv-tests
.venv-tests/bin/python -m pip install -r backend/tests/requirements-unit.txt
.venv-tests/bin/python -B -m pytest backend/tests/unit -v --tb=line
```

Per esportare un report JUnit XML:

```bash
mkdir -p tmp
.venv-tests/bin/python -B -m pytest backend/tests/unit -q --tb=line --junitxml=tmp/unit-results.xml
```


### Cosa coprono gli unit test

| File in `backend/tests/unit` | Casi | Verifiche principali |
|---|---:|---|
| `test_game_rules.py` | 47 | Punteggi e arrotondamenti, squadre, esiti, XP, incrementi per rarità, premi e matchmaking: limiti del 25% in 1v1/2v2/3v3, arrotondamento della soglia, totale di squadra e fallback alle squadre più vicine. |
| `test_players_rules.py` | 59 | ID e nomi, conversione esito/XP posseduta da Giocatori, soglie, totale cumulativo e ricevute degli accrediti passati. |
| `test_collection_rules.py` | 54 | ID delle operazioni, importi, massimali delle tre rarità, impronte delle richieste e tre comuni iniziali. |
| `test_catalog.py` | 34 | Parser, BOM, 40 mostri e distribuzione 22/12/6, ID e statistiche storiche invariati, nomi e metadati dei club, 40 JPEG reali, fallback SVG e 404. |
| `test_gateway.py` | 31 | Scelta del servizio e del metodo, inoltro dei dati, Content-Type, errori, header per il frontend e preflight. |
| `test_http_helpers.py` | 34 | Campi JSON richiesti, contenuti delle RPC, errori delle dipendenze, timeout e risposte non valide. |
| `test_effect_receipts.py` | 18 | Ricevute singole e batch, atomicità, conflitti, commit/rollback e indisponibilità del database di Collezione. |
| `test_encounter_recovery.py` | 13 | Checkpoint prima della consegna, errori in ogni fase, recupero dello stesso premio e stati 200/201/202. |
| `test_service_actions.py` | 34 | Collegamento fra regole e operazioni: niente scritture sui replay, premi e incrementi validi, paginazione e readiness. |
| `test_password_policy.py` | 33 | Limiti 15/128, passphrase senza obblighi di composizione, blocklist, ripetizioni, username, input non validi, rifiuto prima delle scritture e hash senza taglio degli spazi. |
| `test_security.py` | 93 | Autenticazione, JWT, ruoli, scope, proprietà, input ostili, cifratura e audit. |
| `test_tls_configuration.py` | 5 | Verifica CA e hostname nelle connessioni ai database. |
| `test_transactions.py` | 8 | Commit, rollback, chiusure, lock del giocatore occupato e rilascio del lock anche dopo un errore. |

`test_security.py` copre autenticazione, claim JWT, ruoli, scope, proprietà dei dati,
input ostili, password, cifratura e audit. `test_tls_configuration.py` verifica la
configurazione TLS dei collegamenti ai database. I controlli TLS con servizi e database
reali sono descritti nelle guide di componente e integrazione.

Le attese derivano dalle regole del progetto e dai contratti API, con risultati
numerici stabiliti prima della chiamata. I test del matchmaking controllano i confini
del 25% (inclusi gli estremi), l'arrotondamento half-up, il calcolo sul totale del team
in 1v1, 2v2 e 3v3, e il fallback quando non esistono squadre nella fascia. Sostituiscono `RNG.choice`
per ispezionare l'insieme di squadre ammissibili senza dipendere da una singola estrazione casuale.

`conftest.py` importa separatamente i moduli dei sei servizi: ogni `db.py`
e `rules.py` rimane associato al proprio servizio. Una fixture automatica fa
fallire il test se tenta una vera connessione HTTP o MySQL.

`unit_support.py` contiene risposte HTTP, cursori e connessioni in memoria.
Non esegue SQL e non avvia lo stub dei componenti. Nei test di una funzione
Flask usiamo un contesto locale per `request` e `jsonify`, poi chiamiamo
direttamente la funzione Python: nessun server o client HTTP viene avviato.

I test delle ricevute verificano le decisioni del codice Python. Schema SQL, persistenza reale, comportamento di MySQL e comunicazione fra container sono coperti dai test di componente e di integrazione descritti nelle rispettive guide.


### Comandi per verifiche mirate

```powershell
# Solo le regole di Giocatori:
& $unitPython -B -m pytest backend/tests/unit/test_players_rules.py -v --tb=line

# Regole e ricevute di Collezione:
& $unitPython -B -m pytest backend/tests/unit/test_collection_rules.py backend/tests/unit/test_effect_receipts.py -v --tb=line

# Parser e rappresentazioni del Catalogo:
& $unitPython -B -m pytest backend/tests/unit/test_catalog.py -v --tb=line

# Inoltro e instradamento del Gateway:
& $unitPython -B -m pytest backend/tests/unit/test_gateway.py -v --tb=line

# Regole e recupero di Incontri:
& $unitPython -B -m pytest backend/tests/unit/test_game_rules.py backend/tests/unit/test_encounter_recovery.py -v --tb=line

# Tutta la suite con riepilogo sintetico e report XML esportabile:
& $unitPython -B -m pytest backend/tests/unit -q --tb=line --junitxml=tmp/unit-results.xml
$LASTEXITCODE
```

Il codice di uscita deve essere `0`; `--tb=line` mantiene sintetico il dettaglio degli errori.

Per i test di componente eseguiti con Bruno, consultare [COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md).


## Aggiornamento Club edition e policy password

La suite corrente contiene **463 casi**. Per riprovare solo le nuove aree:

```powershell
& $unitPython -B -m pytest backend/tests/unit/test_password_policy.py backend/tests/unit/test_catalog.py backend/tests/unit/test_gateway.py -v --tb=short
```

Usare un virtualenv creato sul proprio computer: un ambiente copiato da un altro
PC può puntare a un interprete inesistente. Il percorso temporaneo della procedura
Windows evita anche di scrivere l'ambiente Python nella cartella condivisa Drive.
