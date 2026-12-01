# Prototipo: responsabilità, dati e recupero degli incontri

Il backend contiene sei container applicativi (Gateway, Auth, Catalogo US-10,
Collezione US-06, Incontri US-14, Giocatori) e cinque container MySQL, per un
totale di undici container backend. Il Gateway non ha un database proprio.
Il frontend Apache viene costruito e avviato separatamente, sulla rete Docker
`bridge`, e non appartiene ad alcuna rete del backend. Il browser chiama solo
il Gateway su `https://localhost:8000`. Il frontend è disponibile separatamente
su `https://localhost:8080`.

| Servizio | Database/container | Rete dati | Volume |
|---|---|---|---|
| Auth | `mysql-auth` / `auth_db` | `auth-data` | `mysql-auth-data` |
| US-06 | `mysql-us06` / `us06_db` | `us06-data` | `mysql-us06-data` |
| US-10 | `mysql-us10` / `us10_db` | `us10-data` | `mysql-us10-data` |
| US-14 | `mysql-us14` / `us14_db` | `us14-data` | `mysql-us14-data` |
| Giocatori | `mysql-players` / `players_db` | `players-data` | `mysql-players-data` |

Ogni rete dati è interna ed è condivisa soltanto dal servizio proprietario e dal
suo MySQL. Il Gateway è collegato soltanto alla rete REST `services`. Soltanto
la sua porta è pubblicata sull'host. Non esistono query o foreign key tra database
di servizi diversi; gli ID esterni vengono scambiati tramite API.

## Responsabilità

- Gateway espone le API pubbliche, verifica il JWT e inoltra il bearer originale
  al servizio destinatario. Anche i microservizi verificano localmente il token,
  il ruolo, lo scope e la proprietà della risorsa. Il Gateway non calcola gli
  effetti di gioco e non conserva sessioni di autenticazione.
- Auth possiede account, hash delle password e ruoli nel proprio MySQL. Implementa
  registrazione, verifica delle credenziali e password grant OAuth2. Firma JWT
  RS256 da 300 secondi e fornisce token di servizio per le comunicazioni interne.
  Solo Auth custodisce la chiave privata; gli altri servizi verificano i token
  con la chiave pubblica, senza introspection a ogni richiesta.
- US-10 possiede i 40 mostri e i valori iniziali. Nomi e ritratti dei club sono
  presentazione: ID, rarità e statistiche originali sono conservati. Il database
  contiene i dati e gli SVG di fallback; i JPEG sono inclusi nell’immagine del
  servizio e distribuiti dal suo endpoint protetto. Il file sorgente del catalogo
  è incluso nell'immagine durante la build per evitare bind mount di file su
  percorsi Google Drive. Per modificarlo occorre ricostruire l'immagine. Gateway,
  US-06 e US-14 usano le stesse route del catalogo; i ruoli ammessi distinguono
  la consultazione utente dalle chiamate interne, senza route duplicate.
- US-06 possiede le collezioni e i valori attuali dei mostri del giocatore.
  La route di inizializzazione è riservata ad Auth e non è esposta dal Gateway.
  Applica premi e potenziamenti soltanto tramite operazioni interne con ricevuta.
  Per un incontro, applica tutti i potenziamenti in un'unica chiamata e transazione,
  conservando una ricevuta idempotente per ciascun mostro.
- US-14 possiede squadre, incontri, snapshot storici e stato di consegna dei
  premi. Verifica proprietà e dimensione delle squadre, estrae gli avversari dal
  catalogo e determina esito e incrementi. Chiede a Giocatori di calcolare e
  registrare gli XP; sceglie i mostri premio e coordina la consegna tramite US-06.
- Giocatori possiede profili, XP cumulativi e il registro idempotente degli
  accrediti. È l'unico servizio che converte l'esito in XP (vittoria 50, pareggio
  25, sconfitta 0) e segnala a US-14 le soglie premio attraversate; non tiene lo stato
  di selezione o consegna dei premi. Non crea giocatori all'avvio: Auth crea il
  profilo e richiede a US-06 la collezione iniziale durante il provisioning al login.
  Password e autenticazione appartengono ad Auth, non a Giocatori.

Le comunicazioni REST usano HTTPS con certificati self-signed; le connessioni
MySQL usano TLS con verifica del certificato e dell'identità del server. Ogni
servizio accede solo al proprio archivio; le operazioni sugli altri dati passano
attraverso API autorizzate.

L'API interna di creazione profili serve al provisioning e ai test, è riservata
ai ruoli autorizzati e non è esposta dal Gateway. Non coincide con la registrazione
pubblica dell'account. Gli ID nei percorsi pubblici non costituiscono autorizzazione.

## Accesso e verifica decentralizzata

`POST /register`, inoltrato dal Gateway ad Auth, crea soltanto l'account. Al primo
`POST /token`, Auth verifica le credenziali, prepara profilo e collezione con tre
comuni tramite Giocatori e US-06, poi emette il token. Le stesse chiamate di
provisioning nei login successivi riconoscono i dati esistenti senza azzerarli.
Il frontend esegue automaticamente il login dopo la registrazione riuscita:
sono due richieste API distinte, pur senza un secondo inserimento delle credenziali.

Il browser conserva JWT e player_id nel `sessionStorage` della scheda e invia
`Authorization: Bearer <JWT>` al Gateway. Non usa cookie per autenticarsi.
Gateway e servizio destinatario verificano localmente firma, claim e permessi;
un giocatore può operare solo sui propri progressi. Le chiamate interne di US-06
e US-14 usano token ottenuti da Auth con `client_credentials`; Auth firma il token
che usa per creare profilo e collezione. Un token utente non autorizza accrediti
arbitrari di XP o premi.

Un token assente, non valido o scaduto restituisce `401`; permessi insufficienti
restituiscono `403`. Esci elimina i dati di accesso locali e torna al login.
Non sono presenti revoca immediata o refresh token: il JWT già emesso rimane valido
fino alla scadenza di cinque minuti. Il logout non elimina i progressi salvati.

## Squadre e regole

Le route di gioco indicate sotto sono quelle del servizio Incontri. Dal browser
passano dal Gateway con prefisso `/api/v1`; le route `/internal` restano riservate.

`PUT /players/{player_id}/team` sostituisce l'intera squadra: consente di
aggiungere, rimuovere e sostituire mostri. Una bozza vuota è salvabile, ma non
può avviare un incontro. Il backend rifiuta più di tre elementi, duplicati e mostri
non posseduti. Ogni nuovo incontro rilegge i valori attuali da US-06.

Per simulare la durata di una sfida, US-14 attende un numero casuale di secondi
da 0 a 1 prima di calcolare un nuovo esito. Una ripetizione della stessa richiesta
recupera l'incontro già salvato senza introdurre una seconda attesa. Gli ambienti
Compose dei test di componente impostano il ritardo a zero.

Gli avversari sono distinti, tanti quanti i mostri schierati e diversi da quelli
del team del giocatore. Il matchmaking confronta i totali delle squadre e sceglie
casualmente fra quelle entro il 25% del punteggio del team del giocatore. La
soglia è arrotondata half-up e vale almeno 1; se nessuna squadra rientra nella
fascia, sceglie fra quelle più vicine per punteggio. Il punteggio di ogni mostro è la media con pesi 7,6,3,5,
arrotondata prima di sommare i punteggi della squadra. Gli arrotondamenti sono
all'intero più vicino con i mezzi verso l'alto, usando aritmetica intera.

Giocatori assegna 50 XP per una vittoria, 25 per un pareggio e zero per una
sconfitta. Incontri determina l'esito e calcola gli incrementi del 10%, 5% o 2%
della differenza dei punteggi, in base alla rarità del mostro del giocatore.
US-06 limita ciascun valore al massimale della rarità. Pareggio e sconfitta non
producono incrementi.

## Soglie premio

Giocatori confronta `XP_prima // 150` con `XP_dopo // 150` e restituisce a US-14
le soglie appena attraversate. Gli XP non vengono consumati. Questo gestisce
anche 125 -> 175 XP e 125 -> 150 XP con un pareggio; il solo controllo
`XP % 150 == 0` non sarebbe sufficiente. La nota sui multipli nelle regole va
letta alla luce del requisito di premiare ogni nuova soglia raggiunta.

La stessa transazione MySQL blocca la riga del giocatore, registra l'evento XP
e aggiorna il totale. La chiave dell'evento è `(player_id, encounter_id)`.
Quando US-14 ripete l'accredito per lo stesso incontro, Giocatori non aggiunge
nuovamente XP e ricostruisce le stesse soglie dalla registrazione dell'evento.
Non esiste una tabella di premi pendenti in Giocatori.

Quando riceve una nuova soglia, US-14 sceglie la rarità con pesi 70/25/5
limitati alle rarità con mostri non posseduti. Poi sceglie uniformemente un
mostro disponibile di quella rarità. Se l'intero catalogo è posseduto, registra
localmente il premio come `exhausted`, senza duplicati. Salva la scelta nel
proprio database PRIMA di chiederne la consegna a US-06.

## Ciclo di vita e richieste ripetute

1. Il client può salvare la squadra con Salva squadra; la salva anche prima di
   avviare un nuovo incontro. Poi invia `POST /players/{id}/encounters` con un
   `request_id` univoco. Non invia punteggi, esiti, XP, avversari o premi.
2. US-14 serializza le operazioni per giocatore usando un lock MySQL nominativo
   legato alla connessione; il lock si libera anche se il processo termina.
3. Prima degli effetti remoti salva un incontro `pending`, con snapshot delle
   squadre, punteggi, esito, incrementi e identificativo della richiesta.
4. Invia a US-06 tutti i potenziamenti in una sola richiesta, che li applica
   insieme nella stessa transazione. Chiede poi a Giocatori il calcolo e l'accredito XP,
   inviando solo l'esito e l'ID dell'incontro. Giocatori restituisce gli XP
   assegnati e le soglie appena attraversate; non conserva lo stato dei premi e
   non aspetta una conferma di consegna. Ogni richiesta usa un identificativo
   stabile; ciascun servizio registra l'effetto e la relativa ricevuta nella
   stessa transazione del proprio database.
5. Per ogni soglia restituita da Giocatori, salva in US-14 la scelta del premio
   e lo consegna tramite US-06. L'ID dell'operazione è stabile e consente a
   US-06 di riconoscere una consegna ripetuta. Giocatori non riceve una conferma.
6. Solo dopo aver completato gli effetti marca l'incontro `completed` e restituisce 201
   alla prima creazione, 200 alle ripetizioni.

Se una dipendenza fallisce dopo il salvataggio, la risposta è 202 con incontro
`pending` e `last_error`. Non si può iniziare un altro incontro né cambiare la
squadra finché quello pendente non viene completato. Ripetere il POST iniziale
con lo stesso `request_id`, oppure `POST /encounters/{id}/resolve` con `{}`,
continua gli effetti senza riestrarre avversari o premi. GET non modifica dati.

Una risposta persa dopo una consegna già avvenuta viene gestita dalla ricevuta
idempotente di US-06. Se un accredito XP viene ripetuto con lo stesso
`encounter_id`, Giocatori restituisce lo stesso totale e le stesse soglie senza
riaccreditare XP. US-14 conserva la scelta del premio e il suo stato di consegna
per il recupero esplicito tramite API/UI; non c'è un worker in background. La
consistenza tra servizi è recuperabile, non una singola transazione distribuita:
durante `pending` alcuni aggiornamenti possono essere già visibili. Il client non
deve considerarli un incontro completato.

## Contratti API

Le specifiche OpenAPI dei sei servizi sono nei rispettivi file `openapi.yaml`
(in sintassi JSON valida anche come YAML). Le copie JSON per la documentazione
sono in `docs/openapi/`. Il README contiene i comandi aggiornati di avvio e test.
Il diagramma `prototype1_architecture.png` e il modello delle minacce descrivono
servizi e confini di fiducia; `ms _architecture_and_comm.txt` dettaglia i flussi.
