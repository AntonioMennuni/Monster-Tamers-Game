# Verifiche di sicurezza

## Bandit, Docker Scout e Trivy — 13 dicembre 2026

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

### Trivy su GitHub Actions

I cinque job Trivy hanno superato i controlli sia sulla [PR #44, commit
`c8a7a9e`](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49139395491)
sia dopo il merge su [`main`, commit `45193aa`](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957).
Il job [`trivy-source-analysis`](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812471)
ha superato le verifiche sui segreti nei sorgenti e sugli errori di configurazione.

Gli altri quattro job hanno analizzato **15 immagini costruite in CI**. Trivy ha
rilevato **0 vulnerabilità High e 0 Critical**. Tutte le immagini hanno superato
anche il controllo separato sui segreti incorporati.

| Job su `main` | Immagini controllate | Numero | High | Critical |
|---|---|---:|---:|---:|
| [Backend](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812597) | Gateway, Auth, Giocatori, Collezione, Catalogo e Incontri | 6 | 0 | 0 |
| [Frontend](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812428) | Frontend Apache e analisi JavaScript | 2 | 0 | 0 |
| [Database](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812585) | `monster-tamers-mysql:26.10.0.1`, condivisa dai cinque database | 1 | 0 | 0 |
| [Strumenti di test](https://github.com/AntonioMennuni/Monster-Tamers-Game/actions/runs/49140109957/job/151162812598) | Bruno, Locust, preparazione dei test di carico e integrazione, stub e generatore di segreti | 6 | 0 | 0 |

Rispetto alle otto immagini di gioco esaminate localmente con Docker Scout,
la CI include anche l'immagine per l'analisi JavaScript e sei immagini di supporto.
Lo [script di verifica](../scripts/security-checks.py) applica il filtro
`--severity HIGH,CRITICAL` e fa fallire il job anche se una vulnerabilità di
questi livelli è ancora priva di correzione. La scansione delle immagini
pubblicate nel registro viene eseguita solo quando la [pipeline](../.github/workflows/ci.yml)
parte su pianificazione o con avvio manuale.

I limiti architetturali e i rischi residui sono descritti nel
[modello delle minacce](../THREAT_MODEL.md) e nel README.
