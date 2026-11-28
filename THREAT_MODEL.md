# Modello delle minacce - Monster Tamers

Questo documento descrive l'implementazione corrente e i limiti residui, non una
certificazione di sicurezza. Riferimenti: laboratori Data Security, Security Analysis,
Access Security e Security Assessment forniti per il progetto.

## Dati, flussi e confini di fiducia

```mermaid
flowchart LR
  U([Giocatore])
  subgraph CLIENT[Browser e frontend separato dalla rete backend]
    F[Apache HTTPS :8080 e JavaScript]
  end
  subgraph EDGE[Porta pubblicata del backend]
    G[Gateway HTTPS :8000]
  end
  subgraph REST[Rete interna dei servizi - HTTPS]
    A[Auth - firma JWT]
    C[Catalogo]
    O[Collezione]
    P[Giocatori]
    E[Incontri]
  end
  subgraph DATA[Cinque reti dati private distinte - TLS e credenziali dedicate]
    DA[(mysql-auth)]
    DC[(mysql-us10)]
    DO[(mysql-us06)]
    DP[(mysql-players)]
    DE[(mysql-us14)]
  end
  U -->|1 pagina HTTPS| F
  F -->|2 browser: registrazione o password grant HTTPS| G
  G -->|3 credenziali HTTPS| A
  A -->|4 account cifrati e hash scrypt su TLS| DA
  A -.->|5 JWT RS256 attraverso Gateway| F
  F -->|6 API HTTPS con bearer| G
  G -->|7 bearer originale - verifica locale| C
  G -->|7 bearer originale - verifica locale| O
  G -->|7 bearer originale - verifica locale| P
  G -->|7 bearer originale - verifica locale| E
  A -->|8 provisioning con identita service:auth| P
  A -->|8 inizializzazione collezione| O
  O -->|9 catalogo con identita service:us06| C
  E -->|10 catalogo con identita service:us14| C
  E -->|10 letture ed effetti autorizzati| O
  E -->|10 profilo e accredito XP| P
  O -->|11 TLS - dati e ricevute proprie| DO
  P -->|11 TLS - profili e XP propri| DP
  C -->|11 TLS - catalogo pubblico| DC
  E -->|11 TLS - squadre e storico cifrati| DE
```

Il frontend non e connesso alla rete REST: le frecce dal frontend rappresentano
le chiamate del JavaScript nel browser. Le reti dati non sono una rete condivisa:
ognuna collega soltanto il suo servizio al suo MySQL. I database non pubblicano porte.
Us06/us14 ottengono da Auth un JWT di servizio e lo rinnovano in prossimita della
scadenza; non contattano Auth per verificare ogni richiesta. Il controllo degli
access token e sempre decentralizzato. Auth non possiede chiavi dei database altrui.

Fuori dal runtime si trovano il repository, il generatore dei segreti e la pipeline.
Il generatore puo creare tutte le chiavi; la distribuzione Compose monta la chiave
privata JWT solo in Auth e una diversa chiave Fernet in ciascun servizio proprietario.
Gli script amministrativi e i runner di prova costituiscono un confine operativo
privilegiato: i loro segreti non sono disponibili al browser.

## Asset e superfici di attacco

- A1: credenziali degli utenti, username, ruoli e nomi dei profili.
- A2: access token, chiave privata RSA, chiavi Fernet e indice HMAC dei nomi utente.
- A3: integrita di collezioni, XP, squadre, incontri e premi.
- A4: credenziali MySQL, volumi e backup.
- A5: disponibilita del login e delle API di gioco.
- A6: eventi di audit e prove di chi ha effettuato un'operazione.
- A7: codice, dipendenze, immagini e workflow di distribuzione.

Superfici: form registrazione/login, endpoint Gateway, endpoint interni raggiungibili
dalla rete REST, canali TLS, SQL, file dei segreti, sessionStorage del browser,
repository e pipeline. Confini: browser/Gateway; Gateway/servizi; ogni servizio/DB;
servizio/servizio; macchina operatore/runtime; codice sorgente/immagini distribuite.

## STRIDE: minaccia, controllo e prova

I test sotto `backend/tests/unit/test_security.py` usano Flask e chiavi effimere;
le richieste in `backend/tests/bruno/security` attraversano i servizi reali.
Covered significa che il controllo e una prova specifica sono presenti. Partial
indica una limitazione esplicita; non si considera coperto un rischio solo perche
lo strumento statico non lo segnala.

| ID | STRIDE e punto | Minaccia concreta | Controllo | Prova | Stato |
|---|---|---|---|---|---|
| T1 | S, login | Un attaccante distingue utenti esistenti o prova password | scrypt con salt, dummy hash, stesso errore, limite richieste | `test_wrong_login_does_not_disclose_account_or_password`, Bruno security/06 | Partial: tentativi distribuiti e password rubate restano possibili |
| T2 | S/T, bearer | Il client modifica il JWT, usa alg none, HS256 o un'altra chiave | RS256 fissato, chiave pubblica prevista, firma obbligatoria | `test_unsigned_and_foreign_signed_tokens_fail`, Bruno security/09 | Covered |
| T3 | S/E, claim | Il client usa un token scaduto, senza exp o destinato a un altro sistema | exp/iat/iss/aud/sub/roles/scope verificati localmente | `test_invalid_claims_are_rejected`, `test_required_claim_cannot_be_omitted`, Bruno security/10 | Covered |
| T4 | E, dati personali | Un giocatore cambia player_id nel percorso | confronto proprietario/sub in ogni servizio | `test_player_cannot_read_another_players_data`, Bruno security/05 | Covered |
| T5 | E, API interne | Un giocatore si attribuisce XP, potenziamenti o premi | ruoli service:us14 e admin; nessuna route Gateway per gli effetti interni | `test_user_token_cannot_assign_progress` | Covered |
| T6 | E, registrazione/scope | Un client richiede ruolo admin o usa game con scope catalog | ruoli scelti dal server e scope verificati | `test_scope_can_limit_an_otherwise_valid_player`, Bruno security/08 e /16 | Covered |
| T7 | T/D, JSON | NaN, infinito, campi duplicati o struttura enorme aggirano validazioni | parser rigoroso, limiti numerici, dimensioni e profondita | `test_hostile_json_is_rejected_at_each_boundary`, `test_body_size_limit_is_enforced`, Bruno /11-/15 | Covered |
| T8 | T, identificativi/SQL | Un parametro diventa parte di una query o risorsa arbitraria | allow-list, range e query parametrizzate | `test_query_parameters_are_allowlisted`, suite componente con ID/importi non validi | Covered per i casi provati; mantenere review delle nuove query |
| T9 | I/T, dati a riposo | Un lettore del volume legge nomi, account o snapshot, oppure altera i ciphertext | Fernet con chiavi esterne e contesto per risorsa | `test_ciphertext_hides_data_and_detects_tampering`, `test_encrypted_profile_is_decrypted_only_for_api`, test ricevute | Partial: metadati indicizzati e contatori di gioco restano in chiaro |
| T10 | I/S, rete | Un intermediario legge credenziali o impersona un servizio | HTTPS/TLS con CA e verifica hostname; MySQL rifiuta TCP non TLS | `test_tls_configuration.py`, `backend/tests/tls_probe.py` | Covered nei canali verificati; proteggere la distribuzione del bundle |
| T11 | R, API/login | Un utente nega l'operazione o fabbrica una riga di log | audit JSON, identita verificata, lunghezze limitate ed escape | `test_gateway_audit_identifies_denied_operation_without_secrets`, `test_audit_cannot_be_split_by_control_characters` | Partial: l'amministratore host puo cambiare i log |
| T12 | I, audit | Password, JWT o query finiscono nei log | niente body/query/header nei log; log HTTP grezzo disattivato | `test_wrong_login_does_not_disclose_account_or_password`, test audit Gateway | Covered per gli eventi applicativi; rivedere ogni nuovo log |
| T13 | D, autenticazione | Molti calcoli scrypt esauriscono risorse o bloccano login | limite locale, body/password limitati, 429 e Retry-After | `test_body_size_limit_is_enforced`; `test_authentication_rate_limit_returns_retry_after` | Partial: limite per processo, nessuna difesa distribuita/volumetrica |
| T14 | I/E, segreti | Una chiave finisce nel repository o in un'immagine | gitignore/dockerignore, copie esplicite, secret per servizio, scansione Trivy | `scripts/security-checks.py --code`, scansioni immagini | Partial: host o backup compromessi espongono i secret file |
| T15 | S/E, replay | Un token rubato o un ruolo cambiato continua a funzionare | bearer breve, TLS, controlli di proprieta e scope | test JWT scaduto e proprieta | Partial: valido fino a exp; nessuna revoca immediata |
| T16 | T, premi | Una ripetizione di rete duplica accrediti o cambia il premio | request_id, ricevute, snapshot e scelta premio persistita prima della consegna | suite integrazione guasto/recupero e `test_encounter_recovery.py` | Covered per gli scenari provati |
| T17 | T/E, dipendenze | Una dipendenza o immagine vulnerabile raggiunge la consegna | versioni fissate, pip-audit/npm audit, Trivy con gate HIGH/CRITICAL, Dependabot | workflow `ci.yml` e script locale | Partial: un nuovo advisory richiede una nuova esecuzione |
| T18 | E, container | Un processo compromesso ottiene privilegi non necessari | utenti non root, porte DB private, sole chiavi necessarie | configurazione Compose, scansione configurazioni e verifica UID | Partial: il kernel Docker e l'host restano nel confine fidato |

## Rischi residui e decisioni

| Riferimento | Probabilita / impatto residui | Decisione e motivazione |
|---|---|---|
| T1/T13 | Media / medio-alto: endpoint pubblico e costo scrypt intenzionale | Mitigazione locale presente; prima di esporre su Internet aggiungere limiti distribuiti per account/origine, osservati tramite audit. |
| T9 | Bassa / medio: richiede accesso al DB o al backup | Accettare metadati indicizzati e contatori in chiaro nel prototipo; account, nomi e snapshot privati sono cifrati. Rivedere prima di introdurre nuovi dati personali. |
| T11 | Bassa / alto: richiede privilegi host | Il gap di assenza di evidenza e chiuso con audit e test. Prima della distribuzione esterna inviare i log a un collector che l'applicazione non puo riscrivere. |
| T14 | Bassa / alto: accesso alla macchina operatore | Secret file fuori da Git e immagini, chiavi diverse per servizio. Backup protetti; per un servizio pubblico spostare le chiavi in KMS/vault. |
| T15 | Media / medio: serve prima sottrarre un bearer | Accettare fino a cinque minuti di validita residua per mantenere la verifica decentralizzata scelta. Rivedere se servira blocco immediato. |
| T17 | Media / alto: dipendenza esterna | Eseguire i gate a ogni push/PR e prima della consegna; attivare gli alert GitHub e applicare gli aggiornamenti soltanto con regressioni verdi. Nessuna CVE HIGH/CRITICAL viene silenziata automaticamente. |
| T18 | Bassa / alto: richiede un foothold o bug dell'host | Runtime non root e separazione dei DB; mantenere Docker/host aggiornati. mTLS/KMS non implementati nel prototipo. |

## Gestione operativa e aggiornamenti

- Password utente: soltanto hash scrypt salato, incluso nel record Auth cifrato.
- Chiavi: generate casualmente e conservate fuori dalle immagini; non eliminarle
  insieme ai volumi da conservare. TLS, firma JWT e cifratura sono chiavi diverse.
- Rotazione TLS: generatore `--rotate-tls` / PowerShell `-Force`, poi ricreazione
  servizi e aggiornamento fiducia del browser. Non ruota le chiavi dei dati.
- Rotazione JWT: sostituire la coppia, ricreare i resource server, rifare i login.
  I token della vecchia chiave diventano invalidi quando tutti i server hanno la nuova.
- Rotazione Fernet/lookup: richiede migrazione e backup; il generatore preserva le
  chiavi esistenti per impedire perdite accidentali. Nessuna rotazione automatica.
- Incidente: isolare il servizio coinvolto, preservare audit/report e backup,
  sostituire le chiavi esposte, ripristinare i dati verificati e rieseguire le prove.
- I token amministrativi dei component test usano un'altra coppia RSA. Le fixture
  non sono credenziali di utenti reali e non sono accettate dal backend ordinario.
