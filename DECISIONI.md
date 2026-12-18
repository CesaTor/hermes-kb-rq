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

## D11 — Il plugin non tocca l'aspetto della finestra

**Problema.** Un tempo serviva rendere la finestra più adatta a un operatore di reparto:
barra laterale più pulita, bot in primo piano. Il lavoro è stato fatto (CSS, contribution
sulla navigazione, `host.revealPane` all'avvio) e ha funzionato… finché la UI di Hermes ha
cambiato da sé: i bot sono diventati la superficie di default e il vantaggio non esiste più.

**Decisione.** Il look è stato rimosso e il vecchio `desktop/plugin.js` è stato eliminato da
questo repo: il plugin qui è **solo backend** (hook, CLI, API dashboard) e la pagina delle
impostazioni vive nel fork ReQurv One. Non disegna nulla, non nasconde nulla, non cambia
l'aspetto dell'app.

**Perché vale la pena tenerlo scritto.** Tre cose che il lavoro ha insegnato e che restano
vere, perché non sono del look ma di Hermes:

1. **La metà desktop di un pacchetto è opt-in.** La cartella in `desktop-plugins/<nome>/`
   che porta `.hermes-package.json` nasce `defaultEnabled: false`
   (`contrib/runtime-loader.ts`): il consenso va dato dall'utente in Capabilities → Plugins.
   Un plugin che si presenta così non si carica da sé e non lo dice: nessun errore nel log,
   nessun effetto visibile. Una cartella *standalone* (solo `plugin.js`, senza marcatore)
   invece si carica: è così che si spiegano i risultati diversi fra le due macchine.
2. **Il loader dei plugin desktop accetta solo `@hermes/plugin-sdk` e `react`.** Un import
   relativo (`./look.js`) fa fallire il plugin intero con `unsupported import`, e il
   sintomo è il silenzio — nel log: `<hermes home>/logs/desktop.log`.
3. **La modalità non è il tab.** `host.setWorkspaceScope` scrive la modalità del workspace;
   il tab davanti è un pannello di un gruppo di tab, e si attiva con `host.revealPane`.

Se un domani Hermes reintroducesse una preferenza per la superficie iniziale
(`hermes.desktop.defaultSurface.v1`), la si userebbe: una preferenza del core vale più di
un plugin che la imita all'avvio.

## D12 — La memoria di un bot gestito ha una copia, non una vita propria

**Problema.** La memoria vive nel profilo Hermes (`memories/MEMORY.md`, `USER.md`) e non
esce da lì: è la scelta che tiene chat e dati personali fuori dalle cartelle condivise.
Ma il profilo è anche l'unica copia: cancellato il bot — o cambiato computer — quella
memoria sparisce, e con essa tutto ciò che l'operatore gli aveva insegnato. Le skill hanno
lo storico, la memoria no.

**Decisione.** Alla fine di ogni sessione, e a ogni `kb check`, i due file di memoria dei
**soli bot che il plugin ha installato** (`plugin-data/<plugin>/bots/<bot>/profile.json`)
sono copiati in `storico/<bot>/memoria/`, dentro la cartella personale dell'operatore, con
un `memoria.json` che registra operatore, bot e digest dei file. Su un'utenza IT
(`--operators`, nessuna cartella personale) non si copia nulla: non c'è un posto personale
dove metterla. Non c'è ripristino automatico: reinstallare un bot resta «senza chat e
memoria».

**Perché una copia e non un ripristino.** La memoria contiene fatti dell'operatore, non
procedure aziendali: rimetterla in un profilo nuovo deciderebbe al posto suo se quei fatti
valgono ancora. La copia serve a non perderli, non a riapplicarli di nascosto.

**Perché in `storico/` e non in `gestite/`.** `gestite/` è la chiusura di una revisione di
skill, vista dall'IT: la memoria non è una revisione e non deve entrare nel giro delle
proposte. `storico/<bot>/memoria/` è già la cartella privata dell'operatore.

**Cosa non fa.** Non tocca la memoria di profili che non abbiamo installato; non cancella
la copia quando il profilo si svuota (l'ultima memoria nota resta); non supera 64 KB per
bot; se il contenuto non è cambiato non riscrive nulla, per non far muovere il cloud a ogni
fine turno.

**Alternative scartate.** Salvare la memoria nella conoscenza di reparto (dato personale in
una cartella condivisa, e dentro il giro delle proposte). Ripristinare automaticamente a
ogni installazione (sovrascriverebbe una memoria nuova con una vecchia). Salvarla solo in
`plugin-data/`: sopravvive all'update ma non al cambio di macchina, che è il caso che conta.

**Prove.** `test_saves_the_memory_of_a_bot_we_installed`,
`test_identical_memory_is_not_written_again`, `test_an_empty_profile_does_not_erase_the_last_copy`,
`test_a_profile_we_did_not_install_is_never_saved`, `test_the_it_view_keeps_no_memory`
(`tests/test_memory.py`), e in `tests/native.py` la copia nello storico dopo un `kb check`
su un bot aggiornato.

## D13 — Il plugin si aggiorna da solo, l'operatore non apre un terminale

**Problema.** Hermes controlla gli aggiornamenti dei plugin una volta ogni 24 ore e non li
applica: l'operatore vede un avviso e, se non lo segue, resta alla versione del giorno in cui
ha installato. Le release cambiano provisioning dei bot e hook, quindi una macchina indietro è
un difetto che si scopre tardi.

**Decisione.** `connect` (profilo che esegue il collegamento), `provision` (ogni profilo di bot)
e `reconcile` (ogni controllo, per le installazioni precedenti) scrivono nella config del
profilo `plugins.auto_update_check_hours: 1` e `plugins.auto_apply: true`. Il tick del gateway
controlla quindi ogni ora e applica con la stessa pipeline di consenso/scan di
`hermes plugins update`: se una release richiede un consenso o viene scansionata come rischiosa
non viene applicata, e resta visibile nell'app.

**Perché non basta documentare `hermes plugins update`.** La guida la segue una persona che non
deve aprire un terminale: chiedere un comando periodico è chiedere che non venga fatto. Il
plugin ha già il permesso di scrivere config (lo fa per `skills.external_dirs`), quindi questa è
la stessa capacità spesa per il proprio ciclo di vita.

**Cosa cambia davvero, e va detto.** `auto_apply` è **globale**, non per plugin: sulla macchina
si aggiornano anche gli altri plugin installati (google, qqbot, weixin, …) che hanno un
aggiornamento. È accettato perché sono pacchetti della stessa distribuzione e la pipeline di
sicurezza è la stessa. Chi lo spegne da Impostazioni → Plugin se lo vede riaccendere al
controllo successivo: è la politica della distribuzione, non una preferenza dell'utente; per
uscirne si disinstalla il plugin o si cambia distribuzione.

**Alternative scartate.** Aggiornamento manuale documentato nella guida (chi non apre il
terminale resta indietro). Auto-aggiornamento scritto dentro il plugin, che sostituirebbe i
propri file mentre è in esecuzione e non ricaricherebbe gli hook già in memoria. Lasciare le 24
ore e accorciare solo l'intervallo: l'operatore vedrebbe un avviso che non sa come seguire.

**Prove.** `test_connecting_turns_on_the_automatic_updates`, `test_other_plugin_keys_survive`,
`test_a_profile_already_set_is_not_rewritten`,
`test_a_plugins_key_of_another_shape_is_left_alone` (`tests/test_updates.py`), e in
`tests/native.py` le due chiavi presenti nella config della home e in quella del bot dopo un
`kb check` reale.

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
