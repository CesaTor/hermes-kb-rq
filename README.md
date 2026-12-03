# Hermes KB

Distribuisce i bot aziendali per reparto in Hermes ufficiale e raccoglie, per la revisione IT, le modifiche fatte alle skill.

Requisiti e decisioni: [PRD](PRD.md) e [specifica tecnica](SPECIFICA.md). Per aggiungere un utente: [procedura IT](docs/IT-AGGIUNGERE-UTENTE.md). La delega ai capi reparto è rinviata: [add-on v2](LATER-ADDON-v2-CAPIREPARTO.md).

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
python3 demo.py scaffold cesatest        # operatore.yaml + storico per ogni bot
hermes kb seal sviluppo
```

## Demo con le due viste

`demo.py seed` riempie due cartelle vuote: la vista IT e la vista di Martina. `exchange` simula la sincronizzazione fra le due (non modifica permessi Nextcloud).

```sh
python3 demo.py seed          # usa KB e KB_OPERATOR nella CloudStorage Nextcloud
python3 demo.py verify        # controlla la struttura attesa
```

Vista IT:

```sh
hermes kb connect --root "$HOME/Library/CloudStorage/Nextcloud-demo201.compose.itservicenet.net-Cesare/KB/Vendite" \
                  --root "$HOME/Library/CloudStorage/Nextcloud-demo201.compose.itservicenet.net-Cesare/KB/Marketing" \
                  --operators "$HOME/Library/CloudStorage/Nextcloud-demo201.compose.itservicenet.net-Cesare/KB/Operatori"
hermes kb check
```

Vista di Martina, su un’altra installazione Hermes (o un’altra macchina):

```sh
hermes kb connect --root "…/KB_OPERATOR/Vendite" --root "…/KB_OPERATOR/Marketing" \
                  --personal "…/KB_OPERATOR/Martina"
hermes kb check
```

Ogni bot creato dopo ReQurv Bridge nasce senza provider: il plugin copia dal profilo principale `model`, `providers.<nome>` e `agent.reasoning_effort: medium` (con `requrv-small-3.8` come default quando il provider lo elenca), solo se mancano. Se il profilo principale non ha un modello, va configurato prima.

Per pubblicare a mano: modificare `distribution.yaml`, `SOUL.md` e `skills/` nella cartella del bot, aumentare la versione, poi `hermes kb seal <bot>` per validarla e riscrivere le impronte. Se non cambi la versione, `seal` rifiuta contenuti diversi.

## Revisione IT

In Impostazioni → Hermes KB premere **Leggi proposte IT**, scegliere la proposta, confrontare i file e confermare. `Pubblica e archivia` crea la versione successiva (patch) e pubblica; `Archivia senza pubblicare` chiude la proposta lasciando intatta la versione ufficiale. Dopo `python3 demo.py exchange` il bot di Martina si riallinea al controllo successivo.

## Verifica

```sh
python3 -m unittest discover -s tests -v        # logica e contratto del backend Desktop
python3 tests/native.py                         # plugin, CLI, hook e rendering su Hermes reale
python3 demo.py verify
```

`tests/native.py` richiede il checkout di Hermes (`$HERMES_CHECKOUT`, default `~/.hermes/hermes-agent`) e usa solo home temporanee.

## Limiti noti

- **Mai verificato:** Desktop con finestra reale, Windows, ACL Nextcloud con account separati. Le prove native usano un solo account e simulano il passaggio fra le viste.
- Il controllo dei bot è **asincrono**: parte da Desktop e il pulsante mostra «Controllo dei bot in corso…». Un bot con turno aperto viene lasciato per il controllo successivo, senza interrompere la chat.
- Il bot non scrive nella conoscenza OKF. L’IT la modifica a mano o con un bot IT.
- Chat, memoria e credenziali restano nel profilo Hermes.
