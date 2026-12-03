# Installazione di Hermes KB su questo computer

Sei Hermes e l’utente ti ha chiesto di leggere questa cartella e seguire le istruzioni. Collega
questo computer alla KB aziendale: installa il plugin **Hermes KB**, collega le cartelle
sincronizzate e installa i bot dei reparti. Un passo alla volta: di’ all’utente cosa stai facendo,
chiedi conferma prima di installare e fermati se un passo fallisce.

## Regole

- Non modificare, spostare o cancellare file nella KB. Scrivi solo nella cartella personale
  dell’utente, dentro `storico/`, e solo tramite il plugin.
- Non cambiare permessi o condivisioni: li decide il gestore documentale (Nextcloud, Drive).
- Non toccare bot o profili che l’utente ha già creato. Non cancellare profili Hermes.
- Non chiedere né scrivere password o chiavi: il modello lo configura l’utente o ReQurv Bridge.
- Se un comando fallisce, copia il messaggio così com’è e fermati. Non usare `--force` per aggirare
  un verdetto di sicurezza.

## 1. Prerequisiti

1. `hermes config get model.default` deve stampare un modello. Se dice «Config key not set», fermati:
   l’utente deve configurare un fornitore di modelli (per ReQurv Hive lo fa ReQurv Bridge).
2. Controlla se il plugin c’è già: `hermes plugins list --plain` e cerca `hermes-kb`.

## 2. Installa il plugin

Il plugin è pubblico: `CesaTor/hermes-kb-rq`.

- **Hermes Desktop (percorso preferito).** Apri il link di installazione; l’utente conferma nel
  dialogo di Hermes:

  ```text
  hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1
  ```

  macOS: `open "hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1"`. Windows PowerShell:
  `Start-Process 'hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1'`. Windows `cmd.exe`:
  `start "" "hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1"`.
  Il dialogo «Unverified» è normale: l’utente legge la fonte e conferma. Se il verdetto è
  «dangerous», non forzare e fermati.
- **Solo terminale:** `hermes plugins install CesaTor/hermes-kb-rq --enable`. Accende la parte
  agente: se l’utente usa Desktop, deve poi attivare **Hermes KB** in Capabilities → Plugins e
  riavviare l’app.

Verifica con `hermes plugins list --plain`: `hermes-kb` deve comparire come attivo. In Desktop deve
esistere **Impostazioni → Plugin → Hermes KB**.

## 3. Trova le cartelle

Questo file sta in `SETUP/`, accanto alle cartelle della KB. Non presumere che l’utente veda
l’albero completo: riceve solo le condivisioni che gli spettano, anche in percorsi diversi.

| Cartella | Cosa contiene |
|---|---|
| `<Reparto>/_azienda_/` | `reparto.yaml`, i bot pubblicati in `bots/<bot>/`, la conoscenza in `conoscenza/` |
| `Operatori/<nome>/` | La cartella personale dell’utente, con `operatore.yaml` e `storico/` |
| `_copy/` | Modelli per l’IT: **ignorali**, non sono reparti |
| `SETUP/` | Queste istruzioni |

Chiedi all’utente dove ha sincronizzato le cartelle e qual è la sua cartella personale. Se non lo sa,
elenca le cartelle leggibili accanto a `SETUP/`: quelle con `_azienda_` sono reparti; quella con
`operatore.yaml` è la sua. Non inventare percorsi.

## 4. Collega la KB

**Computer dell’operatore** — una `--root` per ogni reparto ricevuto, più la cartella personale:

```sh
hermes kb connect --root "<percorso>/Sviluppo" --personal "<percorso>/<nome>"
```

**Computer dell’IT** — i reparti e il contenitore `Operatori/`:

```sh
hermes kb connect --root "<percorso>/Sviluppo" --operators "<percorso>/Operatori"
```

Se una cartella è condivisa a parte, aggiungi un’altra `--root`. Se il comando rifiuta il percorso,
riporta il messaggio: di solito è una cartella non ancora scaricata o un `operatore.yaml` mancante.

## 5. Verifica, scarica e installa i bot

```sh
hermes kb check
```

`check` installa i bot abilitati e allinea le versioni; mostralo all’utente con `hermes kb status`.

- Se compare un file «non disponibile» o «non ancora scaricato», l’utente deve rendere la cartella
  **disponibile offline** nel client cloud (Nextcloud: «Rendi disponibile offline» o disattiva i file
  virtuali; Drive: «Disponibile offline»). Aspetta e ripeti `hermes kb check`.
- Un bot `in uso` aveva un turno aperto: l'allineamento è rinviato al controllo successivo, non è
  un guasto e non va forzato.
- Un bot `non applicato` riporta il motivo, e se il pacchetto è incoerente il messaggio nomina i
  file: leggilo, non aggirarlo.
- Un bot `non offerto; conservato` non è più nel catalogo: resta installato, decide l’utente.
- Un bot `reinstallato` era stato cancellato da Hermes ed è ancora offerto: torna come nuovo, senza
  le sue chat e la sua memoria.

Il plugin copia nel bot il modello, il provider e `agent.reasoning_effort: medium` dal profilo
principale, solo se il bot non ne ha già. Se il controllo dice che il bot non ha un modello, il
profilo principale non è configurato: fermati e chiedi all’utente di configurare il provider
(con ReQurv Bridge è automatico). Non copiare chiavi fra profili di tua iniziativa.

Da qui in poi il controllo parte all’avvio di Desktop e con **Controlla ora** in Impostazioni →
Hermes KB. Non c’è un controllo periodico e non viene mai rimosso un bot.

Dopo aver installato o aggiornato bot, **riavvia Hermes Desktop**: il gateway che serve le chat deve
conoscere i profili nuovi. Se una chat risponde «profile_mismatch», è questo: riavvia l’app.

## 6. Come si lavora

- Il **SOUL** del bot è certificato e viene sostituito a ogni aggiornamento: non si modifica. Per
  un’identità diversa l’utente duplica il bot e lavora sul clone.
- Le **skill** si possono modificare. La prima modifica passa dal tool `kb_prepare_skill`, che crea
  una copia locale; poi si usa `skill_manage` normalmente. Una modifica riuscita diventa una
  revisione in `storico/<bot>/skills/` e vale subito per l’utente, non per i colleghi.
- L’IT esamina l’ultima revisione e la archivia in `storico/<bot>/gestite/`; da quel momento il bot
  torna alle istruzioni aziendali. Le revisioni precedenti restano nello storico.
- Non leggere, spostare o riscrivere `gestite/` e non proporre all’utente una scelta fra due versioni:
  non esiste. Non creare skill con categorie né eliminare skill dalla chat.
- La conoscenza del reparto sta in `_azienda_/conoscenza/` ed è dell’IT: si legge, non si modifica.
- Chat e memoria restano nel profilo Hermes: non copiarle nella KB.

## 7. Solo IT: pubblicare e preparare un reparto

- Pubblicare una modifica approvata: **Impostazioni → Hermes KB → Leggi proposte IT**, confronto,
  **Pubblica e archivia**. Alza la patch da sola. Da terminale, `hermes kb proposals` elenca le
  proposte presenti nelle condivisioni collegate.
- Pubblicare a mano: modifica `SOUL.md` e `skills/` nella cartella del bot, aumenta `version` in
  `distribution.yaml`, poi `hermes kb seal <bot>`. Con la stessa versione e contenuti diversi `seal`
  rifiuta: aumenta la versione.
- Nuovo reparto: `cp -R _copy "<Reparto>"`, rinomina `bots/_copy` con l’id del bot, cambia
  `reparto_id` e `name`, poi `hermes kb seal <bot>`. Nuovo operatore: copia `Operatori/_copy` in
  `Operatori/<nome>`, cambia `operatore_id` e crea `storico/<bot>/` per ogni bot che userà.
- Condividi la cartella personale **creata dall’IT**, non una cartella vuota creata dall’utente:
  altrimenti `operatore.yaml` non arriva. `Operatori/` non si condivide mai con un operatore.

## 8. Chiudi

Riassumi in tre righe: cartelle collegate, bot installati, cosa fare se un bot manca (verificare con
l’IT l’accesso alla cartella del reparto). I bot compaiono nella sezione **Bots** e le loro
istruzioni valgono dalla conversazione successiva.
