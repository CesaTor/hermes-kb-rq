# Aggiungere un utente (procedura IT)

Da seguire quando entra una persona nuova, o quando un operatore cambia reparto. Richiede accesso da amministratore a Nextcloud e all’albero `KB` dell’IT. Non richiede un server: i bot sono profili Hermes sui computer degli operatori.

I modelli stanno in `templates/` del repository: `_copy` è un reparto vuoto, `Operatori/_copy` una cartella operatore, `esempio-sviluppo` il reparto iniziale con un bot completo. Ogni cartella che inizia con `_` è ignorata dal plugin.

## Cosa deve esistere già

- Un reparto configurato: `KB/<Reparto>/_azienda_/reparto.yaml`, i bot in `_azienda_/bots/<bot>/releases/<versione>/` e almeno una release sigillata.
- Il plugin installato sul computer dell’utente:

  ```sh
  hermes plugins install CesaTor/hermes-kb-rq --enable
  ```

  Poi riavviare ReQurv One e verificare che **Impostazioni → Knowledge Base** esista.

## 1. Preparare la cartella personale

Dalla cartella del plugin, dopo aver collegato la vista IT:

```sh
python3 demo.py scaffold <nome>     # crea Operatori/<nome>/ con operatore.yaml e uno storico per ogni bot
```

Oppure a mano, nell’albero `KB/Operatori/`:

```text
Operatori/<Nome in minuscolo>/
├── operatore.yaml          operatore_id: <nome>       ← stesso valore del nome cartella
└── storico/
    ├── vendite/
    │   ├── skills/         ← l’utente scrive qui le revisioni
    │   └── gestite/        ← l’IT archivia qui; l’utente non deve poter scrivere
    └── marketing/
        ├── skills/
        └── gestite/
```

Una cartella `storico/<bot>/` per **ogni bot che l’utente può usare**. I nomi sono gli `id` dei bot (`vendite`, `marketing`), in minuscolo, senza spazi. `operatore_id` accetta solo `a-z`, `0-9` e trattini. Se serve un secondo PC per la stessa persona, usare lo stesso `Operatori/<nome>`: non creare un secondo utente.

## 2. Assegnare i permessi in Nextcloud

| Cartella | A chi | Permessi |
|---|---|---|
| `KB/<Reparto>/` (bot, `reparto.yaml`, conoscenza, documenti) | gruppo del reparto, es. `Vendite` | **Sola lettura** |
| `KB/Operatori/<Nome>/storico/<bot>/skills/` | utente | Lettura e scrittura |
| `KB/Operatori/<Nome>/storico/<bot>/gestite/` | utente | **Sola lettura**; solo IT scrive |
| `KB/Operatori/<Nome>/storico/<bot>/skills/` e `gestite/` | IT (gruppo `KB-IT`) | Lettura e scrittura |
| `KB/Operatori/` | IT | Lettura e scrittura; **mai** condivisa con gli operatori |

**Condividere la cartella creata dall’IT, non una cartella vuota creata dall’utente.** Nextcloud mostra all’utente una cartella con il nome di quella condivisa: se sul suo account esiste già una cartella omonima, la condivisione viene rifiutata o rinominata e `operatore.yaml` non arriva. In quel caso rinominare o eliminare prima la cartella dell’utente.

Regole pratiche:

- **Un solo `operatore_id` per persona.** Due cartelle con lo stesso id (per esempio una copia di lavoro in `Operatori/`) bloccano la revisione IT: il plugin si ferma invece di scegliere.
- **Condividere per gruppo, non per persona.** Nuovo utente = crearlo in Nextcloud e aggiungerlo ai gruppi dei suoi reparti (`Vendite`, `Marketing`): riceve da solo le cartelle giuste. La cartella personale si condivide **solo con la persona** (e con il gruppo IT).
- Nextcloud mostra a chi riceve la condivisione una cartella con il **nome della cartella condivisa**, alla radice dei suoi file. Non serve che l’utente veda `KB/` né che i percorsi coincidano con quelli dell’IT: il plugin riconosce reparti e bot dai file `reparto.yaml`/`distribution.yaml`.
- **Non condividere mai `Operatori/`** con un operatore: vedrebbe gli storici di tutti.
- Se una condivisione di reparto è scrivibile, l’utente può modificare i bot con il file manager, anche se il plugin lo blocca dentro Hermes. Per questo la cartella del reparto va data **in sola lettura**. Se il reparto ha bisogno di una cartella di lavoro condivisa, creare una seconda cartella `<Reparto-lavoro>/` da condividere in scrittura: non deve contenere `_azienda_/`.
- La lettura/scrittura separata su `skills/` e `gestite/` richiede che Nextcloud consenta permessi diversi su due sottocartelle (gruppi con ACL, o due condivisioni distinte). Se la vostra istanza non lo permette, condividere in scrittura solo `<Nome>/storico/<bot>/skills/` e lasciare `gestite/` fuori dalla condivisione dell’utente: l’utente non vedrà l’archivio, ma non potrà nemmeno falsificarlo.

## 3. Riscaldare la cache locale

Nell’app Nextcloud dell’utente, rendere **disponibili offline** le cartelle dei reparti (almeno `_azienda_/`, che contiene i bot). Hermes rifiuta i file non ancora scaricati; il plugin non forza il download.

## 4. Collegare il computer dell’utente

Sulla macchina dell’utente, con i percorsi che vede lui (esempio macOS):

```sh
hermes kb connect \
  --root "$HOME/Nextcloud/Vendite" \
  --root "$HOME/Nextcloud/Marketing" \
  --personal "$HOME/Nextcloud/<Nome>"
hermes kb check
```

`hermes kb check` installa i bot abilitati e mostra `installato` per ognuno. Se l’utente ha una sola cartella che contiene tutte le condivisioni, basta quel `--root`.

**Modello.** Ogni bot appena installato eredita dal profilo principale modello, provider e `agent.reasoning_effort: medium` (anche `requrv-small-3.8` se il provider lo elenca) e le variabili `.env` del provider, solo se mancano; non copia chat o memoria.

## 5. Verifiche da fare subito

1. Nella sezione **Bots** compaiono solo i reparti dell’utente.
2. In una chat del bot, chiedere di leggere un documento di `_azienda_/conoscenza/`: deve riuscirci. Chiedere di modificarlo: deve rifiutare.
3. Chiedere una modifica a una skill: al primo tentativo il bot prepara la copia, poi modifica. Compare `storico/<bot>/skills/<skill>/<revisione>/` nella cartella personale.
4. Nella vista IT: `hermes kb proposals` elenca la proposta; in **Impostazioni → Knowledge Base**, **Leggi proposte IT → confronta → Archivia senza pubblicare** chiude la prova.
5. Riaprire una chat del bot dell’utente: deve usare di nuovo la skill ufficiale.

## 6. Pubblicare una nuova versione

Per pubblicare a mano (primo bot, o modifica fuori dalla revisione IT):

```sh
cd "…/KB/Sviluppo/_azienda_/bots/sviluppo"
# modificare SOUL.md e skills/, poi aumentare version: in distribution.yaml
hermes kb seal sviluppo
```

`seal` valida il bot e riscrive `release.json` con le impronte. Da quel momento i computer lo ricevono al prossimo **Controlla ora** o all’avvio di Desktop. Con la stessa versione e contenuti diversi `seal` rifiuta: aumenta la versione. Per pubblicare una proposta approvata usare invece **Pubblica e archivia** in Desktop, che incrementa la patch da sola.

## Problemi frequenti

| Sintomo | Causa e rimedio |
|---|---|
| `Nessun reparto trovato` | La cartella condivisa non contiene `_azienda_/reparto.yaml` su un livello leggibile. Condividere la cartella che contiene `_azienda_`, non le sue sottocartelle. |
| `Due condivisioni dichiarano lo stesso reparto` | Due cartelle collegate hanno lo stesso `reparto_id`. Lasciarne una o correggere l’id. |
| Un bot è sparito da Hermes | L’utente ha cancellato il profilo: al prossimo `hermes kb check` (o avvio di Desktop) torna come nuovo, senza chat e memoria. |
| Bot non installato, nessun errore | Le liste non si trovano: `hermes kb status` e verificare di aver collegato la cartella del reparto (sola lettura) oltre alla personale. |
| `Sorgente più vecchia della versione locale` | Sul cloud c’è una release precedente a quella installata. Il bot resta fermo: non è un errore da correggere retrocedendo. |
| `Esiste un profilo omonimo non gestito` | Sulla macchina esiste già un bot con quel nome creato a mano. Rinominarlo o eliminarlo consapevolmente; il plugin non lo sovrascrive. |
| `Scaricare offline: …` | File virtuali del client cloud. Renderli disponibili offline e ripetere il controllo. |
| Proposta mai consegnata | La cartella `skills/` dell’utente non è scrivibile, oppure è offline. La proposta resta sul computer e viene ritentata al controllo successivo. |
| `Controllo dei bot in corso…` | Il controllo è asincrono, oppure un bot ha un turno aperto: verrà ripreso al controllo successivo. |
