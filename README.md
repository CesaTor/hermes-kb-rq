# Hermes KB

Distribuisce i bot aziendali per reparto in Hermes ufficiale e raccoglie, per la revisione IT, le modifiche fatte alle skill.

Requisiti e decisioni: [PRD](PRD.md), [specifica tecnica](SPECIFICA.md), [architettura delle cartelle](SPEC-ARCHITETTURA-CARTELLE.md) e [decisioni di implementazione](DECISIONI.md). Per aggiungere un utente: [procedura IT](docs/IT-AGGIUNGERE-UTENTE.md). La delega ai capi reparto è rinviata: [add-on v2](LATER-ADDON-v2-CAPIREPARTO.md).

## Come funziona

```text
KB/Vendite/_azienda_/
├── reparto.yaml                  reparto_id
├── bots/vendite/                 distribution.yaml (versione), SOUL.md, skills/, release.json
└── conoscenza/                   schede OKF, lette dal bot
KB/_copy/                         modello di reparto, ignorato dal plugin
KB/Operatori/_copy/               modello di cartella operatore
KB/Operatori/Martina/             operatore.yaml e storico/<bot>/{skills,gestite}
```

La cartella del bot **è** la versione pubblicata: la versione sta in `distribution.yaml` e
`release.json` ne elenca le impronte. Ogni cartella che inizia con `_` è un modello e non viene
scoperta come reparto, bot o operatore.

- Il plugin scopre i reparti in `_azienda_/reparto.yaml` e i bot nelle loro release: nessun `bots.yaml`.
- Hermes installa e aggiorna i profili; le skill ufficiali restano fuori dalla cartella standard del profilo e sono attive tramite `skills.external_dirs`.
- La prima modifica di una skill certificata passa da `kb_prepare_skill`, che crea la copia locale. Le varianti attive stanno in `skills.create_dir`.
- Una modifica riuscita diventa una revisione immutabile nello storico dell’operatore. L’IT vede solo l’ultima per skill e la archivia in `gestite/`; il bot torna alle istruzioni ufficiali. Le revisioni precedenti restano nello storico.
- Se la chiusura richiede una nuova versione, l’IT pubblica e il bot si riallinea solo **dopo** aver ricevuto quella versione.

## Installare

Il plugin non richiede dipendenze Python oltre a quelle di Hermes. Dal repository pubblico:

```sh
hermes plugins install CesaTor/hermes-kb-rq --enable
```

Per lo sviluppo, al posto del clone:

```sh
ln -s "$PWD" ~/.hermes/plugins/hermes-kb
hermes plugins enable hermes-kb
hermes plugins validate .
```

In Hermes Desktop: Impostazioni → Plugin → Hermes KB.

## Partire da un nuovo reparto

`templates/_copy/` è il modello di reparto, `templates/Operatori/_copy/` quello della cartella di un operatore, `templates/esempio-sviluppo/` il reparto iniziale già pronto, `templates/SETUP/AGENTS.md` le istruzioni che Hermes legge per installarsi e collegare la KB.

```sh
python3 demo.py templates                # copia _copy e Operatori/_copy nella KB
cp -R templates/esempio-sviluppo "…/KB/Sviluppo"
python3 demo.py scaffold <nome> --kb "…/KB"   # operatore.yaml + storico per ogni bot
hermes kb seal sviluppo
```

## Controllare la KB collegata

Non serve una seconda cartella: si controlla l’albero che questo utente vede davvero, con i permessi che ha.

```sh
python3 demo.py verify --kb "…/KB"                                      # bot dei reparti
python3 demo.py verify --kb "…/KB" --operator "…/Operatori/<nome>"     # anche lo storico
```

Stampa una riga per bot con versione e cartella usata, poi `KB PASS`; si ferma con un messaggio esplicito se un bot non è sigillato, se la release è incompleta o se manca uno storico.

Le due viste separate (IT e operatore) restano solo come doppione di prova in `tests/fixtures.py`, dentro una cartella temporanea: servono ai test per simulare quello che l’operatore riceve da una condivisione. Non creano cartelle nel cloud e non toccano i permessi.

L’utente collega una condivisione per reparto più il proprio spazio personale; l’IT collega le condivisioni operative più il contenitore degli storici.

```sh
hermes kb connect --root "…/Vendite" --root "…/Marketing" --personal "…/Operatori/<nome>"
hermes kb connect --root "…/KB/Sviluppo" --operators "…/KB/Operatori"     # IT
hermes kb check
```

Ogni bot creato dopo ReQurv Bridge nasce senza provider: il plugin copia dal profilo principale `model`, `providers.<nome>` e `agent.reasoning_effort: medium` (con `requrv-small-3.8` come default quando il provider lo elenca), solo se mancano. Se il profilo principale non ha un modello, va configurato prima.

Per pubblicare a mano: modificare `distribution.yaml`, `SOUL.md` e `skills/` nella cartella del bot, aumentare la versione, poi `hermes kb seal <bot>` per validarla e riscrivere le impronte. Se non cambi la versione, `seal` rifiuta contenuti diversi.

## Stati del controllo

Ogni voce di `hermes kb status` ha uno di questi stati; `variants` elenca le skill in cui il bot sta usando una copia personale invece della certificata.

| Stato | Significato |
|---|---|
| `installato` | profilo creato ora da questa release |
| `reinstallato` | il profilo era stato cancellato da Hermes ed è ancora offerto: ricreato da zero, chat e memoria non tornano |
| `aggiornato` | versione successiva applicata; configurazione, chat, memoria e varianti pendenti conservate |
| `allineato` | versione e contenuti già corretti |
| `in uso` | un turno era aperto: l’allineamento è rinviato al controllo successivo, il bot non è in errore e la chat non si ferma |
| `sorgente non pronta` | il pacchetto non è valido o completo: il messaggio nomina i file che mancano, avanzano o sono cambiati |
| `non applicato` | l’applicazione è fallita: `error` riporta la causa; finché `install.json` esiste il bot non accetta turni e il messaggio in chat dice perché |
| `non offerto; conservato` | il bot non è più nel catalogo: il profilo resta, decide l’utente |

`variants` compare solo sui computer degli operatori: per ogni skill con una copia locale riporta `skill`, `base` (versione certificata di partenza), `revision` e `pending` (`true` finché l’IT non l’ha archiviata). Serve a rispondere alla prima domanda di ogni supporto: «sto usando la procedura nuova?».

## Revisione IT

In Impostazioni → Hermes KB premere **Leggi proposte IT**, scegliere la proposta, confrontare i file e confermare. `Pubblica e archivia` crea la versione successiva (patch) e pubblica; `Archivia senza pubblicare` chiude la proposta lasciando intatta la versione ufficiale. Quando la condivisione si è sincronizzata, il bot dell’operatore si riallinea al controllo successivo.

## Verifica

```sh
python3 -m unittest discover -s tests -v        # logica e contratto del backend Desktop
python3 tests/native.py                         # plugin, CLI, hook e rendering su Hermes reale
python3 demo.py verify --kb "…/KB"              # struttura della KB come la vede questo utente
```

Il render della pagina Desktop è senza SDK vero (Button e Input sono sostituiti da `<button>`/`<input>`): per vedere il markup che il test controlla, `KB_RENDER_HTML=/tmp/pagina.html python3 tests/native.py` oppure `KB_RENDER_HTML=./pagina.html python3 tests/native.py`, poi aprire il file. La pagina reale sta in Hermes Desktop → Impostazioni → Plugin → Hermes KB.

I test hanno bisogno di `ruamel.yaml`, che è una dipendenza di Hermes: con un `python3` di sistema falliscono all’import. Usare l’interprete di Hermes oppure `uv run --no-project --with ruamel.yaml python -m unittest discover -s tests -v`.

`tests/native.py` richiede il checkout di Hermes (`$HERMES_CHECKOUT`, default `~/.hermes/hermes-agent`) e usa solo home temporanee.

## Limiti noti

- **Mai verificato:** Desktop con finestra reale, Windows, ACL Nextcloud con account separati. Le prove native usano un solo account: il lato operatore è un doppione in cartella temporanea (`tests/fixtures.py`), non una condivisione reale.
- Il controllo dei bot è **asincrono**: parte da Desktop e il pulsante mostra «Controllo dei bot in corso…». Un bot con turno aperto viene lasciato per il controllo successivo, senza interrompere la chat.
- Il bot non scrive nella conoscenza OKF. L’IT la modifica a mano o con un bot IT.
- Chat, memoria e credenziali restano nel profilo Hermes.
