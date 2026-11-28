# Backend Monster Tamers

Le istruzioni aggiornate sono nel [README principale](../README.md): preparazione
dei segreti, avvio, autenticazione, OpenAPI e comandi per tutte le suite.

Il backend comprende Gateway, Auth, Catalogo, Collezione, Giocatori e Incontri,
con cinque MySQL dedicati. Solo il Gateway pubblica HTTPS sulla porta 8000.
Ogni servizio verifica localmente i JWT RS256 e i permessi. Le chiamate fra
servizi usano identita tecniche; i dati privati sono cifrati con chiavi separate.
US-10 condivide le route `/monsters`, `/monsters/{monster_id}` e
`/monsters/{monster_id}/image` tra richieste inoltrate dal Gateway e chiamate
interne di US-06/US-14; la policy distingue i rispettivi ruoli senza duplicare
gli endpoint sotto `/internal/monsters`.

Dalla radice del progetto, dopo aver avviato Docker Desktop:

```powershell
.\scripts\make-secrets.ps1
docker compose -p monster-tamers-prototype -f backend/docker-compose.yml up --build -d --wait
```

Su unita virtuali Drive/OneDrive, usare prima `scripts/prepare-workspace.ps1`
come spiegato nel README principale. Il backend funziona senza frontend.

I vecchi volumi con password predefinite richiedono una migrazione delle
credenziali MySQL; le nuove credenziali non modificano automaticamente gli
account gia presenti. Conservare volumi e chiavi dei dati esistenti.

Le guide dettagliate dei test sono in [tests/test_guides](tests/test_guides).
Le scansioni si eseguono con `scripts/security-checks.py` dalla radice.
