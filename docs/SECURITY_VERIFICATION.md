# Verifica della versione con sicurezza

Per gli esiti aggiornati del 26 novembre 2026 (464 unit, 123 componenti,
94 integrazione e 28 sicurezza API), consultare
[AGGIORNAMENTO_CLUB_EDITION.md](../backend/tests/test_guides/AGGIORNAMENTO_CLUB_EDITION.md).
Le scansioni e le misure di carico riportate sotto restano storiche.

Verifiche locali del **22 novembre 2026**, con Docker Desktop Linux e Python 3.12.
I progetti di prova hanno database e porte propri. Le verifiche non modificano i
volumi del progetto ordinario. I report locali sono in `security-reports/`, esclusi
da Git; per rigenerarli usare i comandi del [README](../README.md).

| Verifica | Risultato osservato |
|---|---|
| pytest | **392 passed**: logica di gioco, API isolate e regressioni di sicurezza |
| Componenti Bruno | **128 richieste**: Catalogo 16, Giocatori 23, Collezione 35, Incontri 54 |
| Integrazione Bruno | **92 richieste**: flusso 68, guasto 5, recupero 10, persistenza 9 |
| Sicurezza Bruno | **16 richieste** con servizi e database reali |
| Locust | Fasi 5/10/30 per tre minuti; **1.845 richieste e zero errori nel CSV esportato** |
| OpenAPI | Sei specifiche 3.1 validate; copie JSON sincronizzate |
| Frontend | Apache HTTPS, pagina login, script, CSP, nosniff e UID non root verificati |
| Verifica decentralizzata | Catalogo, profilo, collezione e squadra rispondono 200 con Auth realmente fermo |

Gli unit test usano dipendenze sostituite in memoria; i test di componente
mantengono MySQL reale e gli stub HTTP previsti. Nei test di integrazione e di
sicurezza sono reali anche Auth, le comunicazioni HTTPS e gli altri microservizi.
I token dei componenti usano una coppia RSA diversa da quella del backend normale.

La prova Locust usa 30 account distinti e JWT del singolo giocatore. Il nuovo
password grant precede la scadenza del token; le operazioni pendenti mantengono ID
e chiave idempotente. La fixture e stata controllata: contiene soltanto username
e player ID. Nel CSV locale la mediana aggregata e 300 ms, p95 4,6 s e p99 8 s.
Sono misure su una singola macchina Docker Desktop; per fissare obiettivi di latenza
occorre ripetere la misura su un ambiente dedicato.

E stata provata anche la configurazione iniziale tramite Docker senza Python,
inclusa l'esecuzione dalla cartella Google Drive. La copia esclude i metadati
`desktop.ini` di Windows e passa da una directory temporanea locale. Una seconda
generazione conserva chiavi, certificati e password MySQL gia presenti.

## Persistenza e trasporto

Dopo la suite di integrazione, `backend/tests/verify-storage.py` ha verificato:

| Dati privati | Righe presenti | Righe cifrate |
|---|---:|---:|
| Account Auth | 1 | 1 |
| Nomi dei profili | 5 | 5 |
| Ricevute Collezione | 58 | 58 |
| Snapshot Incontri | 7 | 7 |
| Squadre | 4 | 4 |

Tutti e cinque i MySQL hanno accettato TLS con verifica di hostname e certificato,
rifiutato TCP senza TLS e accessi senza password, ed eseguito il processo con UID
999. Il controllo non stampa password, chiavi o contenuti dei record.

Il probe TLS su Gateway e Apache ha accettato il certificato attendibile e rifiutato
un certificato non attendibile o un hostname errato. Il frontend e stato controllato
via HTTPS; questi esiti non costituiscono una prova automatizzata completa nel browser.

## Analisi automatica

- **Bandit:** nessun rilievo medio/alto nel codice Python del backend e degli script,
  compresi strumenti e test. Le sole annotazioni locali riguardano ascolto nel
  container (B104), URL HTTPS costanti o validati dei probe (B310), e parsing di SVG
  prodotti dalle fixture locali (B314). Ogni annotazione spiega il contesto.
- **pip-audit:** nessuna vulnerabilita segnalata nei sei insiemi di requisiti runtime e nei
  tre insiemi di requisiti per test, sicurezza e carico, comprese le transitive.
- **ESLint e npm audit:** gate superati. Il frontend non presenta advisory; il runner
  Bruno presenta 12 rilievi moderati, zero alti o critici. Le override nel lockfile
  correggono i rilievi alti delle dipendenze transitive del runner.
- **Trivy segreti e configurazione:** gate superati. La sola eccezione per segreti
  nel codice riguarda il JWT `alg none` deliberatamente falso della prova negativa.
- **Trivy immagini:** **15 immagini distinte, zero HIGH/CRITICAL rilevate**, incluse
  vulnerabilita senza correzione disponibile. Non sono usati ignore delle CVE o
  `--ignore-unfixed`. Il riepilogo JSON locale conserva gli Image ID verificati.

| Immagine verificata | HIGH/CRITICAL |
|---|---:|
| `monster-tamers-image-scan-api-gateway` | 0 |
| `monster-tamers-image-scan-auth` | 0 |
| `monster-tamers-image-scan-players` | 0 |
| `monster-tamers-image-scan-us06-collection` | 0 |
| `monster-tamers-image-scan-us10-catalog` | 0 |
| `monster-tamers-image-scan-us14-encounters` | 0 |
| `monster-tamers-mysql:8.4.13` | 0 |
| `monster-tamers-frontend:scan` | 0 |
| `monster-tamers-bruno:4.3.0` | 0 |
| `monster-tamers-locust:scan` | 0 |
| `monster-tamers-prepare-load:scan` | 0 |
| `monster-tamers-prepare-integration:scan` | 0 |
| `monster-tamers-stub:scan` | 0 |
| `monster-tamers-secrets:scan` | 0 |
| `monster-tamers-js-analysis` | 0 |

L'analizzatore JavaScript usa npm durante la build per installare le dipendenze
ed eseguire `npm audit`, poi rimuove npm e le sue dipendenze incluse
dall'immagine risultante. ESLint viene eseguito direttamente tramite Node:
l'immagine analizzata non contiene quindi il pacchetto `tar` vulnerabile incluso
in npm. Il runner Bruno segue lo stesso approccio: installa e controlla le sue
dipendenze durante la build, poi rimuove npm prima della scansione dell'immagine.

Le immagini dei sei servizi sono costruite con il prefisso del progetto di scansione;
le immagini MySQL sono condivise come contenuto, mentre ogni servizio continua ad
avere un container, un database, credenziali e una rete dati distinti.

La pipeline GitHub Actions e Dependabot sono configurati nei sorgenti. Questa
verifica e locale: non e stata eseguita una pipeline remota su GitHub, ne Docker
Scout. I risultati dipendono dagli Image ID e dal database degli advisory di questa
esecuzione; ripetere i controlli dopo aggiornamenti e prima della consegna.

I limiti architetturali e i rischi residui sono descritti nel
[modello delle minacce](../THREAT_MODEL.md) e nel README.
