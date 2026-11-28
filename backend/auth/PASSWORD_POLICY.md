# Policy delle password

La regola e applicata dal servizio Auth a registrazione, login e CLI:
15-128 caratteri stampabili, spazi ammessi, nessun obbligo di maiuscole,
numeri o simboli. La password non viene tagliata, modificata o registrata nei log.

Il server rifiuta le password della lista locale SecLists, alcune scelte
prevedibili relative al gioco, password uguali allo username e ripetizioni
integrali di brevi sequenze. Il confronto della blocklist ignora maiuscole
e spazi; questa normalizzazione serve solo al controllo, mai all'hashing.
Il controllo locale non richiede servizi esterni e non garantisce il rilevamento
di ogni password presente in una violazione di dati.

Fonte della lista: https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Common-Credentials/10k-most-common.txt
SHA-256 del file: 68782d6a4a19a4768d5f15dd66bd534e7a33055cc755411e33f16d18c50fdcce
Licenza originale: SECLISTS-LICENSE.txt.

Riferimento delle scelte: https://pages.nist.gov/800-63-4/sp800-63b.html
La sola policy non equivale alla conformita completa allo standard.

Hashing scrypt, salt casuale, HTTPS e limite ai tentativi di autenticazione
restano presenti. Non e introdotta una scadenza periodica delle password.
Gli errori specifici sono mostrati alla registrazione; il login non rivela
se uno username esiste. La policy e coperta dagli unit test in
backend/tests/unit/test_password_policy.py e dai casi Bruno 17-28 di sicurezza.
Le credenziali casuali delle fixture amministrative e Locust restano compatibili.
