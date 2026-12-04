# Decisioni

Scelte prese sul campo, con il problema che le ha generate. `SPECIFICA.md` descrive il
contratto; qui sta perché il codice fa una cosa invece di un’altra. Ogni voce indica il
test che la tiene ferma.

## D1 — Una preparazione abbandonata non deve mascherare una release

**Problema.** `kb_prepare_skill` crea in `active/` una copia identica alla certificata.
`active/` ha precedenza sulla directory esterna, quindi quella copia vince. Con
`skills.write_approval` attivo la scrittura dell’agente può restare in sospeso e non
essere mai confermata: `clean_prepared()` girava solo a fine turno **e solo con
l’approvazione disattivata**. Risultato: alla release successiva il bot risultava
`aggiornato 1.0.1` mentre l’utente continuava a girare le istruzioni vecchie, senza
alcun segnale. È esattamente ciò che la specifica vieta («una preparazione non è una
proposta»).

**Decisione.** Due punti, non uno.

1. `pre_llm_call` pulisce le preparazioni all’inizio del turno successivo, quando una
   richiesta di approvazione è per forza già risolta. A fine turno resta la pulizia
   rapida quando l’approvazione è disattivata.
2. `provision()` scarta, **prima** di spostare `external_dirs` sulla nuova versione, ogni
   copia in `active/` identica alla certificata che sta uscendo (`discard_masked`). Questo
   non dipende dagli hook né dalla loro tempistica: è l’unico punto in cui la mascheratura
   non può sfuggire.

**Perché non basta la pulizia a inizio turno.** Gli hook possono non arrivare: processo
chiuso, turno interrotto, `pre_llm_call` saltato da un percorso che non conosciamo. Un
aggiornamento ufficiale non può dipendere da un evento che potrebbe non esserci.

**Alternative scartate.** Pulire a fine turno anche con l’approvazione attiva: si
rischierebbe di cancellare la copia mentre la scrittura è ancora in sospeso, e
l’approvazione successiva scriverebbe sulla certificata. Pulire solo confrontando con la
certificata *uscente* anche senza il punto 1: resterebbe una variante identica attiva per
tutta la vita della versione, che maschera solo gli aggiornamenti futuri e non è visibile.

**Prove.** `test_an_abandoned_preparation_does_not_hide_a_release`,
`test_a_real_variant_survives_a_release` (la seconda impedisce di risolvere il problema
cancellando varianti vere).

## D2 — Il lock di turno è un segnale per l’allineatore, non un permesso per la chat

**Problema.** `pre_llm_call` prendeva un `flock` esclusivo su `turn.lock` e, se non lo
otteneva, **vietava il turno** con «Allineamento del bot non completato». Ma quel lock
esiste perché `reconcile` non aggiorni un bot occupato. Due chat aperte sullo stesso bot,
o un `delegate_task` lanciato da un bot KB (i figli eseguono un turno proprio), si
vedevano rifiutare il turno con un messaggio che parlava di allineamento mentre il bot
era semplicemente occupato. Verificato che `flock` rifiuta il secondo descrittore anche
nello stesso processo.

**Decisione.** Il turno prende il lock se può e tira dritto se non può: la contendicina
non è un errore. Blocca solo `install.json`, cioè un allineamento interrotto. `reconcile`
usa `fs.acquire` e, se il bot è occupato, riporta `in uso` con un avviso e passa al
successivo, senza toccare lo stato gestito e senza trasformarlo in `non applicato`.

**Perché.** Le due responsabilità erano confuse: la chat non deve mai dipendere dal fatto
che l’allineatore abbia finito, e l’allineatore non deve mai applicare una versione sotto
un turno aperto. Tenerle separate rende la delega e le chat multiple innocue.

**Conseguenza accettata.** Con un turno lungo, l’allineamento slitta al controllo
successivo. Era già così; ora è scritto e visibile invece di sembrare un guasto.

**Prove.** `test_a_busy_bot_is_not_a_blocked_bot`, `test_the_alignment_waits_for_an_open_turn`.

## D3 — La causa di un allineamento interrotto va scritta nel marker

**Problema.** `install.json` viene scritto prima dell’installazione e cancellato solo a
successo. Se `hermes profile install` o `config set` falliscono, ogni turno del bot è
bloccato e l’unica indicazione è «Riprova dopo Controlla ora». Il marker conteneva solo
la versione: nessuna causa, e se il controllo continua a fallire l’utente non ha niente
da mostrare all’IT.

**Decisione.** `provision()` registra l’errore dentro `install.json` (`{"version", "error"}`)
e `turn_block()` lo riporta nel messaggio in chat. Il blocco resta: un profilo a metà non
deve accettare turni. Cambia solo che ora è diagnosticabile.

**Alternative scartate.** Lasciare passare i turni con un profilo a metà (chat su skill
inconsistenti); togliere il blocco dopo N tentativi (riapre la finestra che il marker
esiste per chiudere).

**Prove.** `test_a_busy_bot_is_not_a_blocked_bot` (seconda metà).

## D4 — Il rumore del client cloud è ignorato, i file inattesi sono nominati

**Problema.** `.DS_Store` era già escluso, ma `desktop.ini`, `Thumbs.db`, `._*` (AppleDouble
su condivisioni di rete), `~$*` e i lock di LibreOffice dentro `bots/<bot>/` facevano
fallire l’inventario. Il bot diventava `non applicato` con «Copia incompleta o modificata»
e senza dire quale file: costo di supporto puro, perché nessuno di quei file è contenuto
del pacchetto.

**Decisione.** `fs.noise()` esclude quelle famiglie ovunque nell’albero; l’errore di
`verified()` elenca i file mancanti, in più e modificati (primi quattro, poi «e altri N»).
Le copie di conflitto del cloud **non** vengono ignorate: sono contenuto reale e devono
fermare la distribuzione, ma ora hanno un nome nel messaggio.

**Perché.** Ignorare il rumore noto evita guasti che non significano nulla; nominare il
resto trasforma un guasto in un’istruzione per l’IT.

**Prove.** `test_cloud_metadata_is_not_part_of_the_package`, `test_an_unexpected_file_is_named`.

## D5 — L’osservabilità sta nello stato del bot, non in un log

**Problema.** `hermes kb status` diceva `allineato 1.0.1` anche quando l’utente stava
girando una variante su base 0.9. È la prima domanda di ogni supporto («sto usando la
procedura nuova?») e la risposta era sbagliata.

**Decisione.** `revisions.variants()` produce, per ogni skill con una copia in `active/`:
`skill`, `revision`, `base`, `pending` (nessuna chiusura IT la copre ancora). `reconcile`
la mette nella riga del bot, quindi appare in `hermes kb status`, in `last.json` e nella
pagina Desktop. Non aggiunge stato nuovo: sono i dati che il plugin già conosceva.

**Prove.** `test_status_reports_the_variant_in_use`.

## D6 — Se un documento nomina uno stato, un test lo controlla

**Problema.** La skill installata descriveva lo stato `profilo rimosso; conservato lo
storico`, che il codice non produce più da una release. Documentazione e comportamento
erano divergenti senza che nulla lo segnalasse; l’ho trovato per caso.

**Decisione.** `README.md` contiene la tabella degli stati, e
`Documentation.test_every_status_is_documented` verifica che ogni stato dell’elenco
compaia nel README; `test_the_code_reports_no_other_status` verifica che `library.py` non
introduca stati fuori elenco. Aggiungere uno stato obbliga ad aggiornare il README.

**Limite noto.** La skill nel profilo Hermes non è nel repository: la sua coerenza resta
manuale. Il test copre il README, che è la fonte citata dal codice.

## D10 — Il plugin può vivere nel profilo, non solo nella radice

**Problema.** `enroll()` cercava la propria copia in `<root>/plugins/hermes-kb` per collegarla ai
profili dei bot. Hermes però installa un plugin anche in `profiles/<nome>/plugins/`: su
un'installazione per-profilo nessun bot poteva nascere, con il messaggio «Installa Hermes KB
nel profilo principale prima di creare bot». Scoperto provando il reparto IT su un'istanza
pulita.

**Decisione.** `plugin_source()` preferisce la copia condivisa e ricade su quella del profilo
in cui il plugin sta girando. Un solo punto da cambiare, e il comportamento vecchio resta
quello predefinito quando la copia condivisa esiste.

**Prove.** `test_workflow.PluginSource`.

## D8 — L'identità la dichiara un marcatore, non il nome della cartella

**Problema.** Serviva uno script capace di riconoscere cosa contiene una cartella senza
conoscerne in anticipo la struttura — per ricostruire la KB su un PC nuovo, per migrare le
KB esistenti al layout `00/01/10/20` e per generare la guida dei permessi. Il criterio
ovvio (nomi come `KB`, `Operatori`, `bots`) si rompe al primo cliente che usa i propri.

**Decisione.** Ogni oggetto dichiara sé stesso con un file: `reparto.yaml` per un reparto,
`distribution.yaml` + `SOUL.md` per un bot, `operatore.yaml` per una cartella personale,
`SKILL.md` per una skill, `LEGGIMI.md` per la conoscenza, `AGENTS.md` + `SETUP/` per la
radice. Il nome resta cosmetica: numerare, rinominare o tradurre non cambia nulla, e lo
stesso codice riconosce le KB vecchie e nuove.

**Conseguenza.** La scoperta dei reparti accetta due layout (`<reparto>/_azienda_/` come
oggi, `<reparto>/reparto.yaml` come nel canonico): le KB esistenti funzionano senza
migrazione. Costo: una funzione di discovery più tollerante, coperta da test che la
esercitano su entrambi.

**Prove.** `tests/test_adopt.py::Shape`, `Layouts`.

## D9 — Lo script di adozione non sposta mai una condivisione ricevuta

**Problema.** L'utente riceve le cartelle condivise sparse alla radice del mount. La
tentazione è "crea la cartella e sposta dentro": una volta sola per ogni PC.

**Decisione.** `knowledge/adopt.py` sposta solo contenuto **dentro** la KB. Un reparto che
sta fuori, o un figlio diretto della radice, finisce in `manual`: la collocazione di una
condivisione si fa dal cloud (in Nextcloud la cartella predefinita delle condivisioni,
`share_folder`; su Drive e OneDrive la scorciatoia).

**Perché.** Su Google Drive una cartella condivisa è lo *stesso oggetto* del proprietario:
spostarla dal filesystem la sposta per tutti, e nei Drive condivisi non è proprio
possibile. In Nextcloud il mount di una condivisione non è spostabile come una cartella
locale. Uno script che "sistema tutto" in quel modo è il modo più rapido per rompere l'ACL
di un cliente il primo giorno.

**Prove.** `Adopt.test_plan_moves_only_inside_the_kb`,
`Adopt.test_apply_builds_a_kb_the_plugin_can_read`,
`Adopt.test_an_existing_destination_is_not_overwritten`.

## D7 — Lint e CI minimi, con due eccezioni motivate

**Decisione.** `ruff.toml` con `E, F, I, W, B, SIM, RUF`, `line-length 160`; GitHub Actions
lancia lint e test su Python 3.11 e 3.13. Due esclusioni, entrambe perché la regola è
sbagliata per questo codice:

- `N999` — la cartella del plugin si chiama `hermes-kb` perché quel nome è l’id della
  distribuzione che Hermes carica.
- `RUF001` — le stringhe sono in italiano: l’apostrofo tipografico è corretto.

`tests/native.py` non gira in CI: richiede un checkout di Hermes. Resta il comando che si
lancia a mano prima di una release.

## D11 — Il look degli operatori lo installa il plugin, all'avvio

**Problema.** La finestra Desktop, appena aperta, espone dodici voci di navigazione e
atterra sulle sessioni. Per un operatore di reparto il lavoro sono i bot: le sessioni
sono un dettaglio, Messaging/Inbox/Artifacts/Cron non esistono, e Capabilities è la
porta ai Plugin — utile all'IT, rumore per tutti gli altri. In più l'app riapre l'ultima
pagina visitata: se quella pagina è una riga che abbiamo nascosto, il primo avvio dopo
la configurazione finisce in un vicolo cieco.

**Decisione.** `desktop/plugin.js`, in `register()`: CSS (barra laterale senza
stacco), contribution che toglie le quattro righe di servizio, Capabilities nascosta via
CSS, e all'avvio il pannello dei bot messo davanti. Niente è scritto in Hermes: si toglie
cancellando `installLook(ctx)`.

**Vincolo del loader.** Il runtime dei plugin desktop accetta **solo** gli import
`@hermes/plugin-sdk` e `react`; un `./look.js` fa fallire il plugin intero con
`unsupported import` e nessuna delle quattro cose si applica (visto nel log del Desktop il
4/12, `logs/desktop.log`). Per questo il look sta nello stesso file: non è una scelta di
stile, è l'unica forma che il loader accetta.

Due trappole, entrambe costate un riavvio a testa:

1. **`$workspaceMode` non è il tab.** `host.setWorkspaceScope('bots', …)` scrive la
   modalità del workspace (bot mode con un bot scelto), non quale tab è davanti: il tab
   «Bots» è il pannello `hermes-bots:pane` in un gruppo di tab e si attiva con
   `host.revealPane`. La prima chiamata riesce, è idempotente, e non cambia niente di
   visibile — il che la rende difficile da sospettare.
2. **La rotta salvata va cancellata, non solo evitata.** `localStorage` conserva
   `hermes.desktop.lastRoute.profile.<profilo>`; la stessa lista `HIDDEN_ROUTES` che
   governa la contribution pulisce quelle chiavi ed esce con `host.navigate('/')` se la
   pagina corrente è una di esse. Se le due liste divergono, il vicolo cieco torna.

Tre passate a 600/1500/3000 ms perché l'avvio ripristina rotta e tab in più momenti, e
rivelare un pannello già davanti è innocuo.

**Test.** Nessuno automatico: il progetto non ha test JS e questa è UI. Verificato a mano
sulla finestra reale, con tre riavvii dell'app. La forma giusta sarebbe una preferenza
(`hermes.desktop.defaultSurface.v1`) nel core di Hermes: il plugin la aggira, non la
sostituisce.

## Cosa non è stato cambiato, e perché

- **Niente merge fra linee parallele.** Due dispositivi per lo stesso operatore restano
  fuori dal pilot; il plugin conserva e segnala (`parallel`), non fonde. Un merge
  automatico di procedure aziendali è una decisione di processo, non di codice.
- **Niente watcher, niente server, niente coda.** Il cloud resta il trasporto e il
  filesystem il database. Ogni infrastruttura aggiunta va giustificata da un gate ACL
  fallito, non dal desiderio di più controllo.
- **Niente stato «In revisione».** La presenza del file è l’unico segnale; l’archivio è
  append-only. Introdurre uno stato significherebbe un registro del merito che il PRD
  esclude.
- **Firma delle chiusure rinviata.** Se il gate ACL mostrerà che l’operatore può scrivere
  in `gestite/`, la catena probatoria è auto-attestata. Il piano B è una firma Ed25519
  delle chiusure con chiave che resta sui computer IT; non è stato implementato perché
  aggiunge gestione di chiavi a un pilot che non ha ancora provato le ACL.

## Limiti residui

- Il gate ACL con account Nextcloud separati (G4) resta aperto: è l’unica autorizzazione
  reale del sistema.
- La finestra Desktop reale, con SDK vero e file picker, non è mai stata aperta.
- Windows non è stato provato.
- `tests/native.py` esercita gli hook a mano, non tramite un turno con delega: la
  correzione di D2 è coperta al livello dei meccanismi (lock, `turn_block`, `reconcile`),
  non da un subagent vero.
