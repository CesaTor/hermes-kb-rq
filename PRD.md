# PRD — Hermes Knowledge

**Stato:** bozza per il nuovo progetto. Contratti tecnici e prove preliminari: [SPECIFICA.md](SPECIFICA.md).

## Obiettivo

Distribuire in Hermes ufficiale i bot aziendali per reparto. Un **bot è un profilo Hermes**, con le proprie skill certificate. Si parte con **un bot operativo per reparto**, senza imporre questo limite. Martina riceve Marketing e Vendite se le sono condivisi entrambi. La gestione è centralizzata nel reparto IT.

## Ruoli

| Chi | Cosa può fare |
|---|---|
| **Operatore** | Usa i bot e legge i documenti autorizzati. Crea o modifica skill dei propri bot aziendali; non modifica direttamente le skill certificate né la conoscenza OKF. |
| **IT** | Configura accessi, cura la conoscenza, revisiona e chiude le proposte, verifica formato e script e pubblica i pacchetti ufficiali di tutti i reparti. |

Non ci sono ruoli da impostare nel plugin. L’IT assegna le condivisioni nel gestore documentale: **sono i permessi effettivi sulle cartelle a consentire lettura e scrittura**.

## Cartelle

```text
Vista IT
KB/
├── Vendite/
│   ├── _azienda_/
│   │   ├── bots/vendite/                  Profilo operativo e skill certificate
│   │   └── conoscenza/                    Schede OKF del reparto
│   └── …                                 Contenuto del reparto (non nostro)
├── Marketing/…
└── Operatori/Martina/
    └── storico/
        └── vendite/                      Identificativo del bot, univoco nella KB
            ├── skills/<skill>/<revisione>/ Ultima copia da gestire e sue precedenti
            └── gestite/<skill>/<revisione>/ Copie chiuse o superate, conservate
```

```text
Vista Martina, se operatrice in entrambi i reparti
Vendite/       Condivisione operativa, con il suo _azienda_/
Marketing/     Condivisione operativa, con il suo _azienda_/
Martina/       Spazio personale, con storico/; non riceve il contenitore Operatori/
```

Solo l’IT vede l’albero completo e tutti gli storici. Ogni operatore riceve soltanto il proprio spazio personale e le condivisioni operative autorizzate. Non si presume che le condivisioni arrivino sotto la stessa radice, con lo stesso nome o nella stessa posizione: si collegano i percorsi effettivamente ricevuti. Il plugin associa le copie all’identificativo del bot, non al percorso che vede l’IT.

## Configurazione manuale

- **IT:** prepara le condivisioni e pubblica i profili iniziali. I pacchetti validi in `<Condivisione>/_azienda_/bots/` fanno da catalogo, senza `bots.yaml`. Solo l’IT può scrivere nei pacchetti e nell’OKF; gli operatori autorizzati hanno sola lettura.
- **IT:** configura lo storico per bot. Martina deposita copie in `skills/` e legge `gestite/` senza poterla alterare. Solo l’IT archivia le copie in `gestite/`. Verificare i permessi sul cloud effettivo.
- **Operatore:** attiva il plugin in Hermes con il modello già configurato, collega le condivisioni e lo spazio personale, scarica i file in locale e avvia «Controlla ora». Chat e credenziali restano fuori dalle cartelle condivise; la memoria del bot gestito è copiata in `storico/<bot>/memoria/`, nella sua cartella personale. Non deve aggiornare nulla a mano: il profilo tiene il plugin aggiornato da solo.

## Flussi della prima versione

1. **Installare e aggiornare.** Hermes installa i profili offerti dalle condivisioni collegate. Il controllo generale all’avvio di Desktop o su richiesta allinea i bot. Un aggiornamento non cancella chat, memoria o storico e non disattiva una copia personale ancora da gestire. Togliere un bot dal catalogo non cancella il profilo né revoca i permessi. Un bot ancora offerto che l’utente cancella da Hermes viene reinstallato al controllo successivo, senza chat e memoria — la memoria dei bot gestiti resta copiata in `storico/<bot>/memoria/` alla fine di ogni sessione e a ogni controllo, ma non viene riapplicata da sola.
2. **Lavorare con una modifica.** Quando Martina crea o modifica con successo una skill tramite il bot aziendale, la può usare sul proprio profilo. Il plugin sincronizza una copia nello storico del bot; il pacchetto ufficiale non cambia. Letture e scritture fallite non generano copie. Niente pulsante «Proponi» o «Prova la bozza».
3. **Controllare le proposte della settimana.** Per ogni operatore, bot e skill, l’IT vede solo la **revisione più recente da gestire**. Ogni revisione è una copia completa della skill: la decisione vale fino alla revisione esaminata. Il plugin archivia quella copia e tutte le precedenti che essa sostituisce in `gestite/`, senza cancellarle. Se nel frattempo arriva una modifica più recente, resta da gestire. Non c’è stato «In revisione» né un registro di cosa sia stato recepito. Se serve un aggiornamento aziendale, si annota solo la versione minima da attendere.
4. **Riallineare.** Il bot torna alle istruzioni aziendali senza domande quando la sua revisione attiva risulta gestita e l’eventuale versione richiesta è installata. La sparizione da `skills/` non basta. Una skill nuova senza corrispondente ufficiale smette di essere attiva ma resta nello storico. Una copia già superata non torna attiva né ricompare come proposta, anche se il cloud la consegna in ritardo.
5. **Curare la conoscenza.** L’IT cura le schede OKF. Per il pilot l’ontologia si gestisce a mano o con una skill dedicata del bot IT; niente database o raccolta automatica dalle chat. I documenti e i dati aziendali restano nella KB: la skill spiega come usarli.

## Pubblicazione

Solo l’IT può pubblicare. **Pubblicare** significa aggiornare il pacchetto ufficiale nella cartella del reparto (`_azienda_/bots/<bot>/`) e incrementarne la versione, così che Hermes possa distribuirla. I controlli di formato, sicurezza e funzionamento precedono la pubblicazione. Chiudere una proposta senza cambiare il bot non richiede una pubblicazione.

## Pilot

Due reparti con una skill operativa ciascuno, due utenze operatore con accessi diversi e un’utenza IT. Provare installazione da condivisioni separate, lettura dei documenti autorizzati, revisione IT e riallineamento dopo inclusione e non inclusione. Verificare che gli operatori non possano vedere gli storici altrui né alterare le copie gestite, e che l’IT possa archiviare e pubblicare per entrambi i reparti. Provare una copia che sparisce prima di comparire in `gestite/`, una chiusura che arriva prima della release e più revisioni della stessa skill: si esamina solo l’ultima, si archiviano le precedenti e una modifica fatta dopo resta da gestire.
