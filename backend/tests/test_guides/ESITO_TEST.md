# Verifica Club edition e nuova policy delle password

Gli esiti riportati sotto sono quelli dell'esecuzione precedente al batch atomico
degli upgrade. I nuovi test unitari e di componente sono inclusi automaticamente
nella pipeline; il prossimo push o pull request produrrà risultati aggiornati.

I test coprono il catalogo approvato e la policy 15–128 caratteri. Non cambiano formule, XP, premi, matchmaking o dati del giocatore. Componenti, integrazione e sicurezza usano progetti Docker dedicati: non fermano `monster-tamers-clubs` e non cancellano i suoi volumi.

## Esiti osservati 

| Suite eseguita | Risultato |
|---|---:|
| pytest | 464 superati |
| Bruno componenti | 123 richieste superate |
| Bruno integrazione | 94 richieste superate |
| Bruno sicurezza API | 28 richieste superate |

Gli ambienti di prova sono stati arrestati al termine. I log e il report JUnit
locali sono in `tmp/.

## Modifiche verificate

- ID, rarità e valori originali conservati per tutti i 40 mostri; nuovi nomi e metadati dei club.
- Tutti i 40 ritratti presenti come JPEG reali; percorso non arbitrario, endpoint protetto e fallback SVG.
- JPEG di tre rarità letto direttamente dal Catalogo e attraverso il Gateway.
- Password di 15–128 caratteri; nessun obbligo di maiuscole, cifre o simboli.
- Rifiuto di password comuni, ripetitive, uguali allo username, troppo corte/lunghe o non stampabili.
- Registrazione e login con passphrase di esattamente 15 caratteri; spazi conservati e solo hash scrypt salvato.
- Flussi esistenti di gioco, replay, premi, guasto, recupero e persistenza rieseguiti.

Le password amministrative di fixture e quelle Locust, già casuali da 64 caratteri,
restano valide: non è necessario accorciarle o disabilitare la policy.
I dati numerici e gli stati finali delle fixture di integrazione restano invariati.

### 1. Generazione delle collezioni Bruno e Postman

```powershell
python -B backend/tests/generate_bruno.py
python -B backend/tests/generate_integration_bruno.py
python -B backend/tests/generate_password_policy_bruno.py
```

Questi comandi scrivono le richieste e i loro commenti; non eseguono i test.
Il terzo gestisce i casi 17–28 di `security`; i primi 16 restano quelli originali.
Gli export Postman funzionali aggiornati sono in `docs/tests/`.

### 2. Unit test con pytest

```powershell
$unitEnv = Join-Path $env:TEMP "MonsterTamers-unit-tests"
python -m venv $unitEnv
$unitPython = Join-Path $unitEnv "Scripts/python.exe"
& $unitPython -m pip install -r backend/tests/requirements-unit.txt
& $unitPython -B -m pytest backend/tests/unit -q --tb=short --junitxml=tmp/unit-results.xml
```

Attesa: **464 passed**, codice di uscita 0. Non servono container per questa suite.
L'ambiente virtuale deve essere creato sul proprio PC: non riutilizzare quello
copiato dal computer di un altro membro del gruppo.

### 3. Copia locale per Docker, componenti, integrazione e sicurezza

```powershell
.\scripts\make-secrets.ps1
$projectSource = $PWD.Path
$runRoot = & .\scripts\prepare-workspace.ps1
Set-Location -LiteralPath $runRoot

powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_component_tests.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_integration.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1

Set-Location -LiteralPath $projectSource
```

Eseguire un runner alla volta e verificare il codice di uscita 0 prima del seguente.
`make-secrets.ps1` conserva le chiavi esistenti e rinnova i token di prova.
La copia locale evita i bind mount sulla cartella virtuale Drive; il preparatore
rimuove dalla sola copia gli YAML Bruno che non esistono più nei sorgenti.
Dopo ulteriori modifiche, ripetere la copia dalla cartella originale, non da Temp.

Attese:

| Suite | Richieste |
|---|---:|
| Componente Catalogo | 11 |
| Componente Giocatori | 23 |
| Componente Collezione | 35 |
| Componente Incontri | 54 |
| Totale componenti | 123 |
| Integrazione: flusso / guasto / recupero / persistenza | 70 / 5 / 10 / 9 |
| Totale integrazione | 94 |
| Sicurezza API | 28 |

Una risposta 400, 401, 403, 404, 409, 502 o 504 può essere l'esito atteso del caso;
contano gli assert superati e il riepilogo finale. La fase guasto arresta davvero
Giocatori, osservando il punto corretto dai log; il runner lo riavvia per il recupero.

### Uso di Bruno GUI

Aprire la collezione `backend/tests/bruno`, senza mantenere una vecchia copia
importata. Per componenti, integrazione e sicurezza seguire rispettivamente
[COMANDI_COMPONENT_TESTS.md](COMANDI_COMPONENT_TESTS.md),
[COMANDI_INTEGRATION_TESTS.md](COMANDI_INTEGRATION_TESTS.md) e
[COMANDI_SECURITY_TESTS.md](COMANDI_SECURITY_TESTS.md).
L'ordine e gli arresti/riavvii dell'integrazione restano obbligatori anche con la GUI.

## Checklist manuale del frontend

Le suite sopra verificano API e logica: non stabiliscono se colori e impaginazione
sono corretti. Con il gioco normale su `https://localhost:8080`, fare Ctrl+F5 e:

1. Controllare login e registrazione in blu notte e oro, con le tre card decorative.
2. Passare fra Accedi e Registrati: niente descrizione fissa della policy; gli errori delle password non valide restano visibili.
3. Accedere e verificare catalogo, collezione e dettaglio: immagini presenti, niente etichetta UEFA o numero di ranking sulle card.
4. Controllare che dalla home siano assenti il badge Bayern Monaco, il pulsante `?` e i tre puntini del profilo.
5. Modificare la formazione, premere Salva squadra e ricaricare: la selezione deve persistere.
6. Modificare di nuovo la formazione e iniziare un incontro: viene salvata automaticamente e gli avversari si vedono soltanto al risultato completato.
7. Controllare la pagina a larghezza desktop e su uno schermo stretto.

La prova Locust di prestazioni non viene rieseguita in questo aggiornamento;
i report precedenti restano storici e non misurano il costo del nuovo caricamento
immagini nel browser. Nessuna nuova scansione completa delle immagini Docker è
implicita nel superamento di queste suite funzionali.
