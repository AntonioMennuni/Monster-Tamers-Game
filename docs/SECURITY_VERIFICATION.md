# Verifiche di sicurezza

## Bandit e Docker Scout — 13 dicembre 2026

### Analisi statica con Bandit

Bandit 1.9.4, eseguito con Python 3.14.2, ha analizzato **5.274 righe di codice**
in `backend/` e `scripts/`, compresi i test. Ha letto tutti i file e ha applicato
14 esclusioni puntuali tramite commenti `# nosec` con il codice della regola.
Nessuna riga è stata esclusa per intero.

| Esecuzione | High | Medium | Low | Controlli esclusi |
|---|---:|---:|---:|---:|
| Con le esclusioni del progetto | 0 | 0 | 356 | 14 |
| Con `--ignore-nosec` | 0 | 14 | 356 | 0 |

La soglia della pipeline è **Medium**. La prima esecuzione supera il controllo
perché tutte le segnalazioni sono di gravità Low. La voce *Confidence* indica
quanto Bandit è certo del rilievo. Delle 356 segnalazioni, 343 hanno confidenza
alta e 13 media.

La seconda esecuzione ha permesso di verificare quali segnalazioni Medium
vengono escluse e di esaminarne il contesto.

| Regola | Occorrenze | Contesto e motivazione |
|---|---:|---|
| B104 | 7 | I sei servizi Python e lo stub di test ascoltano su `0.0.0.0` per ricevere richieste dagli altri container. Le reti e le porte pubblicate in Compose determinano la raggiungibilità dei servizi. |
| B310 | 5 | Le chiamate a `urlopen()` nel controllo TLS e nella preparazione dei test di integrazione e di carico usano URL HTTPS predefiniti o validati prima della richiesta. |
| B314 | 2 | I test unitari del catalogo usano `ElementTree.fromstring()` per leggere SVG generati localmente dai test. |

Per ripetere le due verifiche dalla radice del progetto in PowerShell, eseguire
i comandi seguenti. La seconda esecuzione restituisce un codice di uscita diverso
da zero per i 14 rilievi Medium.

```powershell
py -m bandit -r backend scripts --severity-level medium
py -m bandit -r backend scripts --severity-level medium --ignore-nosec
```

### Immagini di gioco con Docker Scout

Docker Scout 1.28.0 ha rilevato **0 vulnerabilità Critical e 0 High in ciascuna
delle otto immagini**. Tutte soddisfano la soglia richiesta dal progetto. I dati
provengono dalla riga `Target` di `docker scout quickview` per ogni immagine
locale. I cinque container MySQL usano la stessa immagine, conteggiata una volta.

| Immagine | ID abbreviato | Critical | High | Medium | Low |
|---|---|---:|---:|---:|---:|
| `monster-tamers-clubs-api-gateway:latest` | `f4e4824997eb` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-auth:latest` | `6dd881b36e90` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-players:latest` | `44f171b2cd7a` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us06-collection:latest` | `46f339e2024c` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us10-catalog:latest` | `6359ca8582a6` | 0 | 0 | 5 | 1 |
| `monster-tamers-clubs-us14-encounters:latest` | `c12625976a17` | 0 | 0 | 5 | 1 |
| `monster-tamers-frontend:latest` | `0bdc72ae602d` | 0 | 0 | 0 | 0 |
| `monster-tamers-mysql:26.10.0.1` | `cc15a3ffb7d7` | 0 | 0 | 0 | 0 |

Prima delle correzioni, Scout riportava 7 High per ciascun servizio Python,
8 High per il frontend e 4 Critical e 32 High per MySQL. Le immagini Python
e Apache sono state ricostruite su Alpine 3.25 con versioni aggiornate di
BusyBox e musl. Per MySQL sono stati aggiornati anche `zstd` e `libzstd`.
La build in due fasi copia il filesystem aggiornato nell'immagine finale,
escludendo gli strati che contenevano il binario `gosu` rimosso.

Per ripetere la scansione con Docker Desktop attivo e Docker Scout autenticato,
costruire le immagini con i tag della tabella ed eseguire questo blocco in PowerShell.

```powershell
$images = @(
    'monster-tamers-clubs-api-gateway:latest'
    'monster-tamers-clubs-auth:latest'
    'monster-tamers-clubs-players:latest'
    'monster-tamers-clubs-us06-collection:latest'
    'monster-tamers-clubs-us10-catalog:latest'
    'monster-tamers-clubs-us14-encounters:latest'
    'monster-tamers-frontend:latest'
    'monster-tamers-mysql:26.10.0.1'
)
foreach ($image in $images) {
    docker scout quickview $image
    if ($LASTEXITCODE -ne 0) { throw "Scansione non completata per $image" }
}
```

Per ogni riga `Target` verificare che compaiano `0C` e `0H`. Il codice di uscita
controllato nello script segnala solo eventuali errori di esecuzione. Gli ID
permettono di distinguere build diverse con lo stesso tag. I risultati possono
variare anche dopo un aggiornamento degli avvisi di sicurezza.

**Trivy.** Il 13 dicembre la verifica locale è stata interrotta durante il
download del database. Il controllo sulle immagini aggiornate è quindi in attesa
della prossima esecuzione della [pipeline GitHub Actions](../.github/workflows/ci.yml)
su push o pull request.

## Verifiche precedenti — novembre 2026

Il 26 novembre sono stati riportati 464 test unitari, 123 richieste di componente,
94 di integrazione e 28 di sicurezza API. Le sezioni successive descrivono le
prove del **22 novembre 2026**.

Le prove sono state eseguite con Docker Desktop Linux e Python 3.12.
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

### Persistenza e trasporto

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

### Analisi automatica del 22 novembre 2026

- **Bandit:** nessun rilievo medio/alto nel codice Python del backend e degli script,
  compresi strumenti e test. Le sole annotazioni locali riguardano ascolto nel
  container (B104), URL HTTPS costanti o validati dei probe (B310), e parsing di SVG
  prodotti dalle fixture locali (B314).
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

I limiti architetturali e i rischi residui sono descritti nel
[modello delle minacce](../THREAT_MODEL.md) e nel README.
