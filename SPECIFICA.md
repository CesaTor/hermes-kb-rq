# Hermes Knowledge — Specifica tecnica per ripartire da zero

Il [PRD](PRD.md) è il requisito di prodotto. Questo documento propone un’implementazione indipendente dal repository precedente. Base di riferimento: documentazione e sorgente ufficiale **Hermes v0.23.6**; prove locali sulle primitive con **v0.23.4 su macOS**. Il pilot non è ancora collaudato.

## 1. Il PRD è sufficiente?

**Sì per iniziare un prototipo, no come unica specifica di implementazione.** Sono decisi ruoli, profili per reparto, catalogo dalle condivisioni, uso temporaneo delle varianti, chiusura settimanale e ritorno automatico alla versione ufficiale. Mancano i contratti che impediscono a due implementazioni di comportarsi in modo diverso:

| Punto scoperto nel PRD | Decisione proposta per la prima versione |
|---|---|
| Come si riconoscono reparti, bot e utenti se il cloud cambia nome o posizione alle cartelle? | Identificativi stabili nei metadati; collegamento esplicito dei percorsi effettivamente ricevuti. Nessuna scansione del disco e nessun `bots.yaml`. |
| Dove si trovano le skill effettivamente in uso? | Sul profilo locale: una directory delle varianti attive; una copia locale certificata separata. La KB sincronizzata conserva pubblicazioni e storico, ma non è il catalogo di skill attive di Hermes. |
| Come si capisce che uno spostamento o un aggiornamento è completo? | Copie complete e verificabili; versione ufficiale applicata localmente; chiusura riferita alla revisione esaminata. Un percorso mancante non è una decisione. |
| Come si evita di perdere modifiche concorrenti? | Pilot: un PC che scrive per operatore; una pubblicazione alla volta per bot. Due modifiche indipendenti o due pubblicazioni discordanti non si risolvono con l’ora dei file. |
| Che cosa fanno realmente i diversi ruoli? | ACL del cloud e permessi effettivi sul disco. Gli operatori usano i bot e il proprio storico; solo l’IT può gestire proposte, pubblicare e curare l’OKF. |
| Come si verifica che il risultato funzioni? | Prove obbligatorie in §6, soprattutto sulle condivisioni reali, sull’integrità delle release e sul primo uso utile della skill. |

Non servono un server nuovo, database centrale, migrazioni legacy, watcher del filesystem, coda «In revisione» o gestione dei conflitti esposta all’operatore. Ontologia manuale per il pilot; la sua eventuale skill IT non blocca la distribuzione.

## 2. Cartelle, condivisioni e accessi

L’albero seguente è la vista di chi amministra la KB. È **organizzazione**, non un’assunzione sull’albero locale ricevuto da un altro account.

```text
KB/                                              Vista IT
├── Vendite/                                     Condivisione operativa
│   ├── _azienda_/
│   │   ├── reparto.yaml                         ID del reparto, non lista dei bot
│   │   ├── bots/vendite/releases/1.2.0/          Distribuzione Hermes e manifesto di completezza
│   │   └── conoscenza/                          Schede OKF del reparto
│   └── …                                        Contenuto del reparto (non nostro)
├── Marketing/…
├── _copy/                                        Modello di reparto (ignorato dal plugin)
│   ├── reparto.yaml
│   ├── bots/_copy/                               Modello di bot
│   └── conoscenza/
└── Operatori/Martina/                           Spazio di Martina
    ├── operatore.yaml
    └── storico/
        └── vendite/                             Storico per bot
            ├── skills/<skill>/<revisione>/      Copie ancora da gestire e predecessori
            └── gestite/<skill>/<revisione>/     Copie chiuse o superate
```

```text
Vista Martina
…/Vendite/                 Condivisione operativa autorizzata
…/Marketing/               Condivisione operativa autorizzata
…/Condivisioni/Martina/     Solo il proprio spazio, senza il contenitore Operatori/
```

| Risorsa | Operatore | IT |
|---|---|---|
| `_azienda_/bots/` e `conoscenza/` | Lettura dei reparti autorizzati | Lettura/scrittura su tutti i reparti |
| Contenuto del reparto | Secondo le ACL aziendali | Secondo le ACL aziendali |
| `storico/<bot>/skills/` | Deposita le proprie copie | Legge e può spostare le copie in archivio |
| `storico/<bot>/gestite/` | Legge il proprio archivio, non lo modifica | Scrive in tutti gli archivi |

**Vincolo per il pilot:** una share scrivibile su tutta `Martina/` può propagare i permessi a `gestite/`. Verificare con account reali le ACL del cloud e l’accesso effettivo sul disco. Se non si possono separare i permessi sullo stesso albero, montare deposito e archivio come due share per operatore, mantenendo lo storico per bot in entrambe, oppure scegliere un cloud che supporti le ACL richieste. Tra due mount, archiviare significa **copia completa verificata → rende visibile la chiusura → rimuove la copia dal deposito**; non presuppone uno spostamento atomico. Non condividere `Operatori/` con gli operatori.

### Collegamento manuale

1. L’IT crea gruppi e permessi nel gestore documentale, pubblica il primo pacchetto e prepara gli storici per i bot abilitati. I file necessari devono essere disponibili offline.
2. Sul computer operatore si indica ciascuna condivisione di reparto e lo spazio personale (o i percorsi separati di deposito e archivio). L’IT collega le condivisioni operative e il contenitore `Operatori/` da cui gestisce gli storici. Usa gli stessi identificativi dell’operatore, senza un diverso modello dati.
3. Il plugin verifica ID, duplicati e disponibilità. Un reparto con un secondo bot valido offre due bot; una cartella non collegata non offre nulla. Se una share cambia nome si ricollega il percorso: non si crea un altro profilo. Rifiutare lo stesso `bot_id` proveniente da due fonti incompatibili, senza sovrascrivere il profilo esistente o uno omonimo non gestito.

### Identificativi e metadati minimi

| Oggetto | Contratto |
|---|---|
| Reparto e condivisione | Marcatura piccola, ad es. `_azienda_/reparto.yaml` con `reparto_id`; non elenca utenti né bot. |
| Operatore e storico montato separatamente | `operatore.yaml` con `operatore_id`; se deposito e archivio sono share distinte, identificarle con lo stesso `operatore_id` e il tipo di spazio. Non dedurre l’identità dal nome visualizzato della cartella. |
| Bot | Il `name` di `distribution.yaml` è il `bot_id` stabile e univoco nella KB, valido come nome del profilo. Versione `X.Y.Z` nel manifest: la cartella del bot è l’unica versione pubblicata, senza sottocartelle di release. Accanto a `distribution.yaml` stanno `SOUL.md`, `skills/` e `release.json`, che elenca i file del pacchetto e le loro impronte. Il client verifica tutti i file: il cloud può consegnare il manifest prima dei dati. `release.json` non va passato al payload nativo né modificato a mano: lo scrive `hermes kb seal`. |
| Modelli e cartelle riservate | Ogni cartella il cui nome inizia con `_` è un modello o un dato del plugin: `_azienda_`, `bots/_copy`, `_copy`, `Operatori/_copy`. Il plugin non la scopre come reparto, bot o operatore. |
| Revisione e chiusura | Chiave `(operatore_id, bot_id, skill_id, revisione_id)`. La revisione ha ID univoco, predecessore (se esiste), versione certificata di partenza e impronta della cartella completa. Il revisore verifica la catena dichiarata; la chiusura conserva l’ID esaminato, gli ID dei predecessori coperti e, facoltativamente, `attendi_versione`. Nessun campo «inclusa/rifiutata». |

Gli ID sono per associazione, **non** concedono accesso. Validare nomi e percorsi in ingresso, impedire uscite dalla radice collegata e link simbolici nel materiale classificato come pacchetto. Non usare timestamp, ordine della directory o nomi delle condivisioni per decidere cosa archiviare.

## 3. Che cosa usare di Hermes

| Esigenza | Interfaccia ufficiale | Come usarla nel pilot |
|---|---|---|
| Plugin Python e stato durevole | `plugin.yaml`, `register(ctx)`, `plugins.plugin_storage.plugin_data_dir()`; contesto del profilo tramite `ctx.profile_name` | Un plugin nativo. Stato del profilo in `plugin_data_dir()`; collegamenti comuni salvati nello spazio dati del plugin del profilo principale, leggibili dai profili gestiti della stessa installazione. Non scrivere nella directory del plugin. Installare/abilitare tramite i meccanismi Hermes; non riattivare un plugin spento né replicarlo a mano nei profili. Provare la disponibilità degli hook nel profilo operativo e nel gateway Desktop, non dedurla dal fatto che risponda il backend. |
| Modello e ragionamento | Config del profilo principale (scritta da ReQurv Bridge), `agent.reasoning_effort` | Un profilo creato dopo il bridge nasce senza provider. Il plugin copia nel bot, **solo se mancano**, `model`, l’entry `providers.<nome>` e `agent.reasoning_effort: medium`; se il provider elenca `requrv-small-3.8` lo imposta come default. Copia le variabili `.env` dichiarate dal provider, non altre. Una scelta già fatta dall’utente non viene sovrascritta. Se il profilo principale non ha un modello, il bot resta senza e va configurato. |
| Profili e provider | `hermes profile install <dir>`, `hermes profile update <name>`, `profile info`; launcher pubblico `hermes_cli.chat_launch.hermes_command()` | Lasciare a Hermes installazione, account/modello e aggiornamento del profilo. Sorgente nativa: directory locale **stabile** di quel bot, preparata dal plugin, non il percorso mutevole del cloud né una cartella con nome di versione. Il comando `update` riusa il percorso registrato. Niente `--force` su omonimi; preservare `config.yaml` e non copiare credenziali tramite la KB. Setup modello/profili da verificare con il provider del pilot. |
| Variante attiva e certificata | `skills.create_dir`, `skills.external_dirs`, disattivazione delle skill di progetto (`skills.project_discovery`) | Per profilo: `create_dir` = varianti attive locali; `external_dirs` = copia locale verificata delle certificate di quel bot. La variante omonima prevale; la cartella standard `skills/` e le skill di progetto hanno priorità ancora maggiore. Per i profili pilot evitare omonimi, opt-out delle skill di serie dove previsto, non distribuire la stessa skill dentro `skills/` del profilo e non caricare lo storico. Niente modifiche a file interni di Hermes per risolvere la precedenza. |
| Prima modifica di una certificata | Tool nativo `skill_manage`, `ctx.register_tool()` per la preparazione della variante, `pre_tool_call` come controllo di flusso | `skill_manage` modifica dove trova la skill: la precedenza serve solo **dopo** che la variante esiste. Nel prototipo l’hook blocca la modifica diretta a una certificata e indica all’agente il tool di preparazione, poi l’agente ritenta con `skill_manage`. Preparare senza sovrascrivere una variante esistente; una preparazione non è una proposta e, se la modifica non viene confermata, non deve lasciare una copia identica a mascherare aggiornamenti futuri. L’hook non è una barriera di sicurezza. |
| Registrare una modifica riuscita | `on_skill_lifecycle` come segnale, filtrato per azioni di mutazione; `post_tool_call` con `status` e risultato per i tool supportati | L’evento lifecycle può arrivare anche da `loaded`: ignorare letture. `post_tool_call` arriva anche per errori, blocchi e annullamenti. Verificare che i file locali siano davvero cambiati e salvare una sola revisione. Provare `create`, `patch`, file di supporto, batch e scritture in attesa di approvazione. Nessuna cattura generica da terminale, editor o chat. |
| Momento del controllo | Azione Desktop; opzionale `on_session_open` e `on_session_start` | «Controlla ora» e avvio Desktop richiamano lo stesso servizio, con blocco locale per bot contro controlli sovrapposti. `on_session_open` può anticipare un controllo locale ma il turno attende solo per un tempo limitato; `on_session_start` arriva **dopo la costruzione del prompt**. Non aggiornare a metà turno né promettere che una chat già costruita rilegga le skill: vale dalla prima nuova sessione aperta dopo un allineamento completato. |
| Desktop, configurazione e comandi di gestione | SDK `ctx.registerSettingsPage`, `ctx.files.requestFolder`, `ctx.rest`; `dashboard/manifest.json` + `plugin_api.py`; `ctx.register_tool`/`ctx.register_skill` per eventuale supporto all’IT | Questo repo è il backend del plugin: `dashboard/manifest.json` + `plugin_api.py` espongono `/validate`, `/connect`, `/apply`, `/state`, `/check`, `/proposals`, `/review`, `/close` al solo profilo proprietario locale, con gate `HERMES_DISTRIBUTION=reagent` o marker `distribution`. La pagina Desktop vive nel fork ReQurv One; non c’è più `desktop/plugin.js` qui. Il backend ricontrolla percorsi, permessi, revisione e versione; la pubblicazione parte da una conferma esplicita nella UI del fork. |

`skills.write_approval` di Hermes può chiedere conferma **prima di una scrittura locale**: non è la revisione settimanale del plugin e non va scavalcato se l’azienda lo impone. `Managed Scope` può fissare impostazioni amministrative ma non sostituisce le ACL e non è indispensabile al pilot. Non usare metodi privati per forzare il reload del prompt, gestire database Hermes o cancellare profili.

## 4. Flussi da implementare

### A. Installazione e aggiornamento

1. Individuare i pacchetti validi nelle sole share collegate. Per ogni bot vale la cartella pubblicata e la versione del suo `distribution.yaml`; mai retrocedere rispetto alla versione installata. Se il pacchetto non è completo, sigillato o la cartella non è raggiungibile, avvisare e mantenere l’ultimo stato verificato. Non equiparare assenza momentanea a revoca o cancellazione.
2. Verificare e preparare una copia locale completa. Il pacchetto contiene `distribution.yaml`, identità del profilo e skill certificate; niente chat, memoria, credenziali o impostazioni arbitrarie fornite dagli operatori. Preparare separatamente il payload nativo del profilo, **senza copiare le certificate nella directory standard `skills/`**; le certificate si attivano tramite la directory esterna locale. Configurare solo le chiavi necessarie con `hermes -p <profilo> config set` (`skills.external_dirs`, `skills.create_dir`, `skills.project_discovery`); per leggere la configurazione effettiva usare `hermes_cli.config.load_config_readonly()`. Non sostituire l’intero `config.yaml`.
3. Applicare tramite CLI nativa. Registrare la nuova versione come applicata solo quando profilo, configurazione necessaria e catalogo delle certificate sono pronti. Se l’installazione del profilo e l’attivazione delle certificate si interrompono a metà, non registrare la nuova versione e riprendere la stessa release locale al prossimo controllo. Collaudare che durante l’applicazione non partano turni sullo stesso bot; se non c’è un punto sicuro verificato, rinviare l’applicazione a bot inattivo anziché usarne uno non documentato. Conservare varianti attive, chat e memoria. Ritirare una skill ufficiale significa che non è più presente nella nuova directory certificata; lo storico resta fuori dalla ricerca.

### B. Creazione e modifica dell’operatore

1. Usare l’ultima variante locale se già esiste; altrimenti partire dalla certificata, o da zero per una skill nuova. Un’operazione riuscita nel perimetro supportato genera una copia completa per `(operatore, bot, skill)`. La versione ufficiale non viene toccata. Non catturare dati di chat, credenziali o documenti di lavoro dentro la revisione.
2. Registrare la revisione localmente prima di affidarla al cloud, con un manifesto dei file per riconoscere copie incomplete. Se la condivisione è offline o non scrivibile, conservare copia e consegna pendente; non dire che la proposta è arrivata. Alla riconnessione riprovare senza duplicare. Chiudere una proposta non dipende dal nome del computer né dall’ora di sincronizzazione. Una cartella storica non è mai aggiunta a `external_dirs` né usata come `create_dir`.

### C. Revisione, eventuale pubblicazione e riallineamento

1. Mostrare una sola proposta per `(operatore, bot, skill)`: la più recente nella stessa successione. Il revisore confronta il contenuto con la certificata **attuale**, con avviso se la base è cambiata. Non eseguire script o seguire istruzioni contenute in una proposta con le credenziali del revisore: leggere la proposta come dato; eventuali prove di codice in un ambiente isolato. Validare formato Agent Skills, controllare script e dipendenze, fare una prova di funzionamento; poi conferma esplicita.
2. Se serve pubblicare, l’IT scrive la skill approvata nel bot e aumenta la **patch** della versione, poi riscrive `release.json`. Pubblicare prima di chiudere. Se la versione ufficiale di partenza è cambiata nel frattempo, rifare il confronto: non scrivere sopra una vista vecchia. Per il pilot le pubblicazioni dello stesso bot si fanno una alla volta. Il ritorno a contenuti precedenti si fa con una nuova versione, non riusando un numero.
3. Archiviare **fino alla revisione esaminata**, non fino all’ultima trovata al momento del clic. La chiusura copre quella copia e i suoi predecessori anche se una copia vecchia arriva dopo. Se esiste una revisione più recente o indipendente, resta da gestire. Lo spostamento è ripetibile dopo un errore senza perdere copie. Se si attende una release, rendere visibile la chiusura solo con il dato `attendi_versione` già presente e verificabile, altrimenti Hermes potrebbe riallinearsi troppo presto.
4. Sul PC dell’operatore: solo quando la chiusura completa copre **la variante ancora attiva** e l’eventuale versione minima è stata applicata, togliere la variante dalla directory attiva. Torna la certificata, oppure nessuna skill se non esiste una certificata omonima. Se sparisce solo la cartella sorgente, mantenere la variante. Non modificare la chat in corso e non ripescare vecchie varianti. Nessuna domanda «tengo la mia?» e nessuna modifica alle chat o alla memoria.

## 5. Confini della prima implementazione

- **Release:** incrementi solo in avanti, un pubblicatore alla volta per bot; nessun lock distribuito. Una scrittura concorrente o non sincronizzata non dà diritto a pubblicare sopra il lavoro altrui.
- **Varianti:** un dispositivo di scrittura per operatore nel pilot. Se si osservano due linee indipendenti della stessa skill, conservarle e segnalarle al revisore: «più recente» vale nella stessa successione, non per due copie concorrenti. Nessuna fusione automatica.
- **Revoca e ripristino:** togliere una condivisione controlla l’accesso futuro nel cloud, non cancella le copie già scaricate. Il plugin non rimuove profili quando un bot esce dal catalogo. Un bot **ancora offerto** che l’utente cancella da Hermes viene reinstallato al controllo successivo, come nuovo: chat e memoria eliminate non tornano (la memoria dei bot gestiti resta però copiata in `storico/<bot>/memoria/`: è una copia, non un ripristino automatico). Se il cliente richiede blocco o cancellazione offline su revoca, è un requisito distinto di gestione dispositivi.
- **Aggiornamenti del plugin:** la guida non chiede comandi periodici. `connect`, `provision` e ogni controllo scrivono nel profilo `plugins.auto_update_check_hours: 1` e `plugins.auto_apply: true`: il plugin si aggiorna da solo, con la pipeline di consenso/scan di Hermes. `auto_apply` è globale di profilo, non per plugin (D13).
- **Distribuzione:** nessun segreto nella KB e nessuna sincronizzazione automatica delle chat, né scrittura generica nella conoscenza dai bot operativi. Unica eccezione: la memoria (`memories/MEMORY.md`, `USER.md`) dei **soli bot installati dal plugin**, su utenza operatore, è copiata in `storico/<bot>/memoria/` dentro la cartella personale — mai pubblicata, mai in `gestite/`, mai letta da altri percorsi (D12). Una conferma nella UI non sostituisce i permessi del sistema.

## 6. Gate per il pilot

| Prova | Esito necessario | Stato |
|---|---|---|
| Primitive native: install/update da percorso locale; priorità e rimozione della variante | Configurazione e memoria salve all’update; `config set` salva l’elenco `external_dirs` per profilo, anche con spazi; rimossa la variante, Hermes vede la certificata, mai lo storico. | **Verificato** su v0.23.4 macOS, in cartella temporanea, con una skill di prova; nessun codice del vecchio plugin. |
| Onboarding e profili, sulla release scelta | Due reparti montati anche con nomi e percorsi diversi. Martina vede entrambi i bot, l’altro utente solo quello autorizzato. Solo l’IT trova le proposte di entrambi gli operatori da `Operatori/`. Ogni profilo usa il proprio modello/config e riceve gli hook previsti. | Da verificare su v0.23.6/Desktop e OS del cliente. |
| ACL positive e negative sul cloud reale | Martina non scrive nella libreria, nell’OKF o in `gestite/` e non legge gli storici altrui. L’IT può scrivere OKF, archiviare e pubblicare in entrambi i reparti. | **Gate prima di scegliere la topologia; da ripetere prima della consegna.** |
| Copia e cattura delle modifiche | Copia prima della modifica; lettura e fallimento non generano copie; creazione, modifica e file di supporto riusciti sì. Una scrittura Hermes in attesa non genera una falsa proposta, e il commit approvato viene rilevato una sola volta. Recupero dopo offline/riavvio. | Da provare anche nei flussi con approvazione Hermes, senza disattivarla. |
| Sequenza delle revisioni | Tre revisioni: si mostra solo l’ultima; chiusura archivia le precedenti, anche se una arriva tardi. Una quarta, fatta durante la revisione, resta attiva e da gestire. Skill nuova non integrata: non più attiva, storico intatto. | Da verificare. |
| Pubblicazione e sincronizzazione fuori ordine | Archivio arrivato prima della versione, file incompleti, sparizione momentanea e riavvio a metà non fanno perdere la variante. Dopo la versione valida e la chiusura completa il bot torna alla certificata. Nessun aggiornamento applicato durante un turno. | Da verificare. |
| Pubblicazione e distribuzione Hermes | Richiesta confermata dall’IT, release successiva distribuita senza sovrascrivere configurazione personale, chat, memoria o varianti pendenti. `hermes plugins validate` e `hermes plugins doctor` passano sul nuovo plugin. | Da verificare quando esiste il prototipo. |

**Ordine raccomandato:** prova ACL con il cloud effettivo → prova su Hermes Desktop di installazione, prima modifica e hook nei profili → implementa storico, revisione IT, chiusura e aggiornamento. Portare nel nuovo repo i documenti di progetto, non il codice storico.

### Riferimenti ufficiali (Hermes v0.23.6)

- [Sviluppare plugin, storage e validazione](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/developer-guide/plugins/index.md) · [API pubbliche](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/developer-guide/plugins/public-api.md)
- [Distribuzione e comandi dei profili](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/reference/profile-commands.md#hermes-profile-install) · [Launcher pubblico](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/user-guide/features/plugins.md#a-plugin-with-its-own-chat-client)
- [Cartelle e precedenza delle skill](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/user-guide/features/skills.md#redirecting-skill-creation-skillscreate_dir) · [Approvazione delle scritture](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/user-guide/features/skills.md#gating-agent-skill-writes-skillswrite_approval)
- [Hook documentati](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/user-guide/features/hooks.md#plugin-hooks) · [Esito delle chiamate ai tool](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/developer-guide/observer-hooks.md#tool-lifecycle)
- [SDK Desktop e backend](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/developer-guide/desktop-plugin-sdk.md#a-backend-for-your-plugin) · [Managed Scope](https://github.com/NousResearch/hermes-agent/blob/v0.23.6/website/docs/user-guide/managed-scope.md)
