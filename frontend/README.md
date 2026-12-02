# Frontend Monster Tamers

Applicazione statica HTML/CSS/JavaScript servita da Apache HTTPS in un container
separato sulla rete `bridge`. Il browser chiama soltanto il Gateway su
`https://localhost:8000`; il container Apache non accede alle reti dei database.

Per i comandi completi di build, certificati e avvio consultare il
[README principale](../README.md). La pagina e su `https://localhost:8080`.

La pagina iniziale consente registrazione e login reali. `auth.js` invia le
credenziali tramite HTTPS al Gateway, usa il password grant OAuth2 e conserva
il JWT in `sessionStorage` della scheda. La password viene cancellata dai campi.
`api-client.js` e `gameplay.js` inviano il bearer per catalogo, immagini, profilo,
collezione, squadre e incontri del giocatore autenticato. Un `401` richiede un
nuovo login; **Esci** elimina il token locale. Il backend decide gli esiti.

I token scadono dopo cinque minuti. Non sono implementati refresh token o revoca
immediata. Le protezioni CSP, CORS e gli header sono configurati lato server.
`app.js` e un vecchio file non caricato dalle pagine e non incluso nell'immagine.

ESLint con plugin di sicurezza e `npm audit` sono eseguiti dal controllo
`scripts/security-checks.py --code`. Le versioni sono fissate nel lockfile.


## Club edition: revisione grafica

Il catalogo mostra 40 creature ispirate ai club della graduatoria concordata:
6 epici, 12 rari e 22 comuni. I valori numerici e gli identificativi sono quelli
originali. `club-cards.css` applica le cornici metalliche e la presentazione
blu notte alle card. `club-theme.css` coordina sito e login con pannelli blu ardesia e accenti oro. La pagina di accesso presenta tre illustrazioni decorative locali e mantiene il modulo di autenticazione originale.

La formazione selezionata si vede prima di iniziare; gli avversari sono mostrati
nella schermata separata dei risultati soltanto dopo il completamento. Le card
nel risultato usano i valori dello snapshot iniziale, mentre i potenziamenti
sono indicati separatamente. Le immagini passano dall'endpoint autenticato del
Catalogo. I font sono locali, con licenze in `assets/fonts`.

Le verifiche aggiornate di catalogo, JPEG e policy delle password sono descritte
in `backend/tests/test_guides/AGGIORNAMENTO_CLUB_EDITION.md`. Le suite API non
misurano la resa visiva dei CSS: la checklist del frontend è separata.
