# Test di sicurezza API con Bruno

Questa guida descrive la suite Bruno avviata da
`backend/tests/run_security_tests.ps1` o `backend/tests/run_security_tests.sh`. Verifica il comportamento di sicurezza dell'API attraverso Gateway e Auth reali; non è la suite dei test di componente
né quella dei test funzionali d'integrazione.


## Esecuzione completa

Eseguire i comandi dalla root di `lab_project`.
Richiesto Docker Desktop avviato.

Su windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-secrets.ps1
docker version
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1
```

Il primo comando genera certificati e secrets se non sono già presenti. Il secondo deve mostrare sia Client sia Server. Il terzo avvia l'intera suite.


Su Linux:

```bash
bash scripts/make-secrets.sh
docker version
bash backend/tests/run_security_tests.sh
```

Lo script crea l'ambiente isolato Docker `monster-tamers-access-tests`,
costruisce le immagini, avvia i servizi e i database temporanei, crea l'account tecnico di test e lancia Bruno CLI. Le richieste attraversano Gateway e microservizio Auth reali su HTTPS; Bruno usa il bundle CA montato nel container e verifica i
certificati. Non serve aprire la GUI Bruno.

La suite usa un database MySQL temporaneo e non modifica volumi o dati del progetto ordinario `monster-tamers-prototype`. Al termine lo script elimina l'ambiente di test e i suoi volumi anche in caso di errore. Se tutto passa, stampa `Tutte le prove Bruno di sicurezza sono passate.`; un errore interrompe
la suite e mostra i log di Auth e Gateway. Le richieste fallite e le asserzioni sono visibili nell'output del terminale;


## Casi verificati

La cartella `backend/tests/bruno/security/` contiene 28 richieste, eseguite in
ordine. Verificano:

1. registrazione di un account di prova e login OAuth2 password grant;
2. accesso del giocatore al proprio profilo;
3. rifiuto di una richiesta senza token (`401`) e dell'accesso al profilo di un altro giocatore (`403`);
4. rifiuto di una password errata e uso di uno scope insufficiente (`403`);
5. rifiuto di token con algoritmo `none` o scaduti (`401`);
6. rifiuto di input JSON ostili o ambigui: `NaN`, esponenti che produrrebbero `Infinity`, caratteri NULL, chiavi duplicate e body oltre il limite;
7. rifiuto del tentativo di assegnarsi il ruolo `admin` durante la registrazione;
8. policy 15–128: password corte, troppo lunghe, comuni, ripetitive, uguali allo username e tipi non validi;
9. registrazione e login con una frase di esattamente 15 caratteri, senza cifre, maiuscole o simboli, e provisioning del profilo;
10. JPEG attraverso il Gateway: rifiutato senza bearer e disponibile con token valido.

Le prime richieste preparano account e token temporanei riutilizzati dai casi successivi; per questo non vanno eseguiti i singoli file fuori sequenza. Il token scaduto è una fixture firmata fornita dal secret locale `expired-token`.


## Ambiente mantenuto e verifica decentralizzata opzionale

Per lasciare attivo l'ambiente dopo una suite riuscita, usare `-KeepRunning`:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\backend\tests\run_security_tests.ps1 -KeepRunning
```

Con Bash, usare `--keep-running`:

```bash
bash backend/tests/run_security_tests.sh --keep-running
```

Questo permette di eseguire anche la verifica che i servizi continuino a
validare token già emessi mentre Auth è fermo:

```powershell
.\.venv-tests\Scripts\python.exe backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

Su Linux, usare il Python del virtualenv dopo aver installato le dipendenze:

```bash
.venv-tests/bin/python backend/tests/verify-decentralized.py
docker compose -p monster-tamers-access-tests -f backend/docker-compose.yml -f backend/compose.security.yaml down --volumes --remove-orphans
```

Il primo comando opzionale richiede le dipendenze Python del progetto di test,
incluso `requests`; il secondo arresta e rimuove soltanto l'ambiente di sicurezza.
Se non si usa `-KeepRunning`, il runner esegue già la pulizia automatica.


## Distinzione dagli altri controlli

- Gli unit test di sicurezza sono in `backend/tests/unit/test_security.py` e vengono eseguiti insieme agli altri unit test con pytest.

- I test di componente e d'integrazione verificano soprattutto i flussi funzionali; usano HTTPS e token validi, ma non sostituiscono questa suite di
  richieste negative.

- La verifica di certificati non attendibili e hostname errati è descritta nella guida dei test d'integrazione, nella sezione sulla prova TLS.


I casi 17–28 sono riproducibili con:

```powershell
python -B backend/tests/generate_password_policy_bruno.py
```

Le credenziali amministrative restano casuali da 64 caratteri; le nuove fixture
passphrase sono solo dati di prova pubblici e non account del giocatore.
