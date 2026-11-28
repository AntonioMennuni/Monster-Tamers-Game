# Verifica HTTPS/TLS - 20 novembre 2026

Esecuzione completa dopo l'introduzione dei certificati self-signed e dei
collegamenti HTTPS/TLS. Le prove di handshake verificano certificato fidato,
CA non fidata e hostname errato; i test applicativi usano il bundle CA.

| Verifica | Risultato |
|---|---|
| Unit test pytest | 320/320 passati |
| Componenti Bruno: Catalogo, Giocatori, Collezione, Incontri | 16 + 23 + 35 + 54 richieste passate |
| Integrazione Bruno attraverso Gateway HTTPS | 92/92 richieste passate nelle quattro fasi |
| Certificato Gateway | Certificato e hostname validi accettati; CA non fidata e hostname errato rifiutati |
| MySQL US-06 | Connessione verificata con TLS_AES_128_GCM_SHA256; connessione in chiaro rifiutata |
| Frontend Apache | Risposta HTTP 200 dentro HTTPS su porta 8080; processi Apache eseguiti come `www-data` |

Per i comandi ripetibili e la procedura di fiducia dei certificati, consultare
le guide di unit, componente e integrazione linkate sotto. Questa esecuzione
aggiorna le verifiche TLS rispetto ai risultati storici riportati più avanti.

## Risultati applicativi precedenti - 15 novembre 2026

Eseguiti sulla versione aggiornata del progetto, nell'ordine: unit test,
test di componente e integrazione dei servizi reali tramite Gateway.
Tutte le prove riportate qui sotto sono passate. L'estensione degli unit test
ha separato alcuni calcoli da HTTP/database e corretto la gestione di un errore
di connessione in Collezione; le modifiche e le regressioni sono descritte sotto.

Comandi ripetibili:

- [Unit test](../../backend/tests/test_guides/COMANDI_UNIT_TESTS.md).
- [Test di componente](../../backend/tests/test_guides/COMANDI_COMPONENT_TESTS.md).
- [Integrazione: esecuzione completa, GUI e risultati attesi](../../backend/tests/test_guides/COMANDI_INTEGRATION_TESTS.md).

## Unit test e componenti (esecuzione storica del 15 novembre)

| Livello / servizio | Richieste HTTP | Test JavaScript Bruno | Asserzioni HTTP Bruno | Esito |
|---|---:|---:|---:|---|
| Unit test dei cinque servizi | - | - | - | 315/315 con pytest, exit code 0 |
| Catalogo | 16 | 15/15 | 16/16 | PASS, exit code 0 |
| Giocatori | 23 | 22/22 | 23/23 | PASS, exit code 0 |
| Collezione | 35 | 34/34 | 35/35 | PASS, exit code 0 |
| Incontri | 54 | 52/52 | 54/54 | PASS, exit code 0 |
| Totale componenti | 128 | 123/123 | 128/128 | PASS |

Il generatore e lo stub erano già stati aggiornati al contratto attuale:
Giocatori restituisce `reward_thresholds`; Incontri conserva scelta e stato dei
premi. Le regole pure non sono cambiate.

Gli unit test erano inizialmente eseguiti con `unittest` e riportavano 19 metodi
passati. La conversione a pytest 9.2.0 aveva prodotto 38 casi sulle regole di
US-14, contando separatamente gli input parametrizzati. La suite è stata poi
estesa ai cinque servizi: esecuzione definitiva **315 passed in 2.56s**, exit
code 0, con zero errori e zero fallimenti nel report JUnit.

| File unitario | Casi passati |
|---|---:|
| `test_catalog.py` | 26 |
| `test_collection_rules.py` | 54 |
| `test_effect_receipts.py` | 15 |
| `test_encounter_recovery.py` | 13 |
| `test_game_rules.py` | 40 |
| `test_gateway.py` | 27 |
| `test_http_helpers.py` | 34 |
| `test_players_rules.py` | 64 |
| `test_service_actions.py` | 34 |
| `test_transactions.py` | 8 |
| Totale | 315 |

Le regole di Giocatori sono state separate in `backend/players/rules.py`:
validazione, soglie e risultato degli accrediti ripetuti. Quelle di Collezione
sono in `backend/us06/rules.py`: identificativi, importi, massimali, impronte
delle operazioni e scelta dei comuni iniziali. Le transazioni restano nei
servizi proprietari e i Dockerfile includono i nuovi moduli.

È stato corretto un errore nella gestione di Collezione: il fallimento
dell'apertura della connessione era fuori dal blocco `try` degli effetti.
Adesso anche quel caso e il fallimento della creazione del cursore restituiscono
`503 collection_unavailable`; una connessione già aperta viene annullata e
chiusa. Due test dedicati verificano questi casi.

Dopo queste modifiche sono stati ricostruiti e rieseguiti i due componenti
interessati: **Giocatori 23/23** e **Collezione 35/35**, exit code 0. È stata
anche ricostruita e rieseguita l'intera integrazione: **92/92 richieste**, con
le quattro fasi tutte passate e script exit code 0. I risultati Catalogo e
Incontri nella tabella dei componenti provengono dalle esecuzioni precedenti;
il loro codice applicativo non è stato modificato da questa estensione.

Tutti gli unit test usano dipendenze in memoria e bloccano connessioni HTTP o
MySQL accidentali. I controlli delle funzioni Flask chiamano direttamente il
codice con un contesto locale: non avviano server. Parser e SVG usano file
temporanei e il catalogo corrente `docs/monsters.txt`. I comandi completi e il
perimetro di ogni file sono in `COMANDI_COMPONENT_TESTS.md`.

Sono stati aggiunti due casi di componente Giocatori: ripetere `win-3` quando il
totale attuale è già 300 deve restituire la ricevuta originale a 175 XP e la
soglia `[150]`, lasciando il profilo a 300 XP. Il profilo non deve esporre
`pending_rewards`.

Era rimasto un vecchio YAML dopo la rinomina del caso 43 di Incontri. È stato
rimosso; il generatore ora elimina i file generati non più definiti, evitando
di eseguire richieste obsolete. La suite definitiva Incontri è stata rieseguita
con 54 richieste, tutte passate. La prima verifica con il residuo contava 55
richieste: il risultato definitivo in tabella riguarda la collezione ripulita.

## Integrazione attuale

| Fase | Richieste HTTP | Test JavaScript Bruno | Asserzioni HTTP Bruno | Esito |
|---|---:|---:|---:|---|
| Flussi completi | 68 | 68/68 | 68/68 | PASS |
| Guasto reale di Giocatori | 5 | 5/5 | 5/5 | PASS |
| Recupero dell'incontro pendente | 10 | 10/10 | 10/10 | PASS |
| Persistenza dopo riavvio dei servizi | 9 | 9/9 | 9/9 | PASS |
| Totale integrazione | 92 | 92/92 | 92/92 | PASS, script exit code 0 |

Questi conteggi includono le richieste inviate da Bruno e non tutte le chiamate
interne generate dai servizi o le chiamate della preparazione iniziale.
Ogni test JavaScript può contenere più confronti.

Verificato attraverso il Gateway reale:

- Catalogo, filtro, dettagli e immagine SVG, con riuso delle attese pubbliche
  dei componenti; corretta propagazione degli errori del servizio.
- Tre comuni iniziali, squadre valide e non valide, proprietà dei mostri e
  rifiuto di un esito imposto dal client.
- Calcolo indipendente di punteggi, esito, XP e incrementi sugli snapshot
  effettivamente restituiti; avversari reali distinti e diversi dal team.
- Vittorie certe in 1v1, 2v2 e 3v3 mediante giocatori preparati con API reali,
  mantenendo casuale il matchmaking e invariato il catalogo.
- XP 125 -> 175 -> 225 -> 275 -> 325, con un premio per soglia 150 e 300;
  consegna verificata rileggendo Collezione e XP verificati in Giocatori.
- Richieste ripetute e `/resolve` di incontri già completati senza nuovi
  accrediti, potenziamenti, premi o righe nello storico.
- Snapshot storici conservati dopo i potenziamenti e paginazione inoltrata
  correttamente dal Gateway.
- Catalogo interamente posseduto: 175 XP conservati, premio `exhausted` in
  Incontri e 40 mostri distinti in Collezione.
- Arresto del vero container Giocatori durante un incontro: incremento già
  applicato in Collezione, HTTP 202 e incontro pendente in Incontri; lettura
  del profilo tramite Gateway con HTTP 502.
- Riavvio di Giocatori, blocco delle nuove azioni durante `pending`, recupero
  dello stesso esito e consegna di un solo premio a 150 XP. Il potenziamento
  già applicato non viene sommato una seconda volta.
- Riavvio dei processi Giocatori, Collezione e Incontri, mantenendo vivi i
  MySQL: XP, mostri e storico rimangono disponibili attraverso le API.

## Ambiente e limiti della verifica

- Docker Engine 29.8.2, Docker Compose 5.5.1, MySQL 8.4.13 e Bruno CLI 4.3.0.
- Integrazione nel progetto `monster-tamers-integration`: cinque servizi reali
  e quattro MySQL temporanei, quattro reti dati private, Gateway su porta 5300.
  Nessuno stub. I servizi e i collegamenti derivano dal Compose del prototipo.
- Il ritardo dell'incontro è configurato a cinque secondi per applicare il
  guasto dopo la lettura del profilo. Non cambia le regole di gioco.
- La preparazione crea dati tramite API interne reali; le richieste di verifica
  passano tutte dal Gateway. Non vengono scritti dati tramite SQL dai test.
- I database temporanei restano vivi durante il controllo dei riavvii: questa
  prova riguarda il riavvio dei processi applicativi, non l'arresto dei MySQL.
- La perdita della conferma dopo una consegna è coperta dai componenti con lo
  stub; il guasto reale di integrazione riguarda l'indisponibilità di Giocatori.
- Esecuzioni registrate via CLI. Le collezioni GUI e gli export Postman sono
  disponibili, ma non sono stati eseguiti con quei client. Non sono state
  eseguite prove di carico o prove dell'interfaccia frontend.

Gli ambienti di prova sono stati rimossi dopo le esecuzioni. I volumi del
backend normale non sono stati usati o modificati.

---

## Esiti storici - 13 novembre 2026 (prima della modifica del flusso premi)

Questi risultati sono storici e non validano il refactoring corrente. Le collezioni
di test sono state aggiornate; rieseguire i comandi descritti in `COMANDI_COMPONENT_TESTS.md`
per registrare nuovi esiti.

Ordine di esecuzione: unit test, poi componenti. Tutti i comandi ripetibili
sono in [COMANDI_COMPONENT_TESTS.md](../../backend/tests/test_guides/COMANDI_COMPONENT_TESTS.md).

| Livello / servizio | Richieste HTTP | Test JavaScript Bruno | Asserzioni HTTP Bruno | Esito |
|---|---:|---:|---:|---|
| Unit test regole | - | - | - | 19 unit test superati, OK |
| Catalogo | 16 | 15/15 | 16/16 | PASS, exit code 0 |
| Giocatori | 27 (storico) | 26/26 (storico) | 27/27 (storico) | PASS, prima della modifica |
| Collezione | 35 | 34/34 | 35/35 | PASS, exit code 0 |
| Incontri | 54 | 52/52 | 54/54 | PASS, exit code 0 |
| Totale componenti | 132 (storico) | 127/127 (storico) | 132/132 (storico) | PASS, prima della modifica |

I test JavaScript contengono più confronti su dati e chiamate. Le richieste di
preparazione e controllo dello stub sono incluse: 132 non significa 132 endpoint
distinti. Gli errori HTTP deliberati e gli incontri pendenti (202) sono successi
quando corrispondono all'attesa esplicita del caso.

## Ambiente

- Immagini dei servizi costruite dai Dockerfile del progetto, senza modifiche
  al codice applicativo per far passare i test.
- Quattro progetti Compose separati dal backend normale, con MySQL 8.4.13
  temporaneo per componente e senza accesso ai volumi del backend normale.
- Stub Flask che registra le chiamate per le dipendenze HTTP di Collezione e
  Incontri; nessuno stub applicativo per Catalogo e Giocatori.
- Bruno CLI 4.3.0 nel runner Docker e richieste YAML OpenCollection.
- Timeout HTTP delle dipendenze a 0,4 secondi soltanto nei Compose di prova;
  il ritardo deliberato dello stub è di 2 secondi.

## Copertura osservata

- Catalogo: 40 mostri, distribuzione 22/12/6, filtro, dettagli e SVG, percorsi
  pubblici e interni, rarità non valida e risorse assenti.
- Giocatori (risultati storici): 50/25/0 XP, attraversamento 125 -> 175,
  seconda soglia a 300, premi pendenti/confermati/esauriti, ripetizione e conflitto eventi.
- Collezione: tre comuni distinti, inizializzazione una volta sola, chiamate al
  catalogo, premi senza duplicati, incrementi idempotenti, massimali, input
  invalidi, errori/risposte non JSON/timeout della dipendenza e successivo recupero.
- Incontri: team validi e invalidi, 1v1/2v2/3v3, punteggi attesi indipendenti,
  vittoria/pareggio/sconfitta, payload XP e incrementi, snapshot dello storico,
  ripetizioni senza chiamate aggiuntive, errori e timeout.
- Recupero dopo risposta persa DOPO una consegna simulata: pending, blocco di
  nuove azioni, ripresa senza doppio effetto e senza nuova scelta del premio.
- Catalogo già interamente posseduto: nessuna consegna e diritto chiuso come esaurito.

Questi esiti riguardano i singoli componenti. Non attestano ancora integrazione
dei servizi reali tramite Gateway o prestazioni sotto carico. La GUI Bruno usa
gli stessi file, ma le esecuzioni registrate qui sono via CLI. L'export JSON è
compatibile Postman; non è stato eseguito con Postman.

