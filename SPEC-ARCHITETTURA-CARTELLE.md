# Architettura delle cartelle

Specifica del layout della KB, dei marcatori che dichiarano l'identità di una cartella e
delle regole che l'adozione automatica deve rispettare. `SPECIFICA.md` descrive il
funzionamento del plugin; qui c'è solo *dove stanno le cose*.

## Principio

**L'identità la dichiara un file, non il nome della cartella.** Un reparto è un reparto
perché contiene `reparto.yaml`; un bot perché contiene `distribution.yaml`; una cartella
personale perché contiene `operatore.yaml`. Di conseguenza: rinominare, numerare o tradurre
una cartella non rompe nulla, e uno script può riconoscere la struttura senza conoscerla in
anticipo.

## Layout canonico

```text
<radice della KB>/                 es. ~/Nextcloud/KB
├── AGENTS.md                      rimando a 00-Sistema/AGENTS.md
├── SETUP/AGENTS.md                istruzioni di installazione (lette da Hermes)
│
├── 01-Biblioteca/                 sola lettura — una condivisione per reparto
│   ├── 01-Strategia/
│   │   ├── reparto.yaml           reparto_id: strategia
│   │   ├── bots/<bot>/            distribution.yaml, SOUL.md, skills/, release.json
│   │   └── conoscenza/            schede del reparto (solo IT)
│   └── 02-Marketing/
│
├── 10-Reparti/                    scrittura — una condivisione per reparto
│   ├── 01-Strategia/              area del reparto: contenuto loro, non nostro
│   └── 02-Marketing/
│
└── 20-Operatori/<nome>/           scrittura personale, una condivisione per persona
    ├── operatore.yaml             operatore_id: <nome>
    └── storico/<bot>/{skills,gestite}
```

Il numero è lo stesso nei due alberi: `01-Strategia` in biblioteca e `01-Strategia` in
`10-Reparti` sono lo stesso reparto, visto dai due lati.

`10-Reparti/<reparto>` nasce **vuota** e resta nostra solo come cartella: il contenuto lo
mette il reparto e non ci riguarda. Non generiamo sottocartelle, non ne leggiamo i file,
non imponiamo una struttura.

## Marcatori

| Oggetto | File marcatore | Fratelli attesi | Se manca |
|---|---|---|---|
| Radice KB | `AGENTS.md` | `SETUP/AGENTS.md` | non è una KB |
| Reparto | `reparto.yaml` | `bots/`, `conoscenza/` | `bots/` viene creato |
| Reparto, layout attuale | `_azienda_/reparto.yaml` | `_azienda_/bots/` | da migrare |
| Bot | `distribution.yaml` | `SOUL.md`, `skills/` | pacchetto incompleto |
| Pacchetto sigillato | `release.json` | `distribution.yaml` | da sigillare con `seal` |
| Skill | `SKILL.md` | — | — |
| Cartella operatore | `operatore.yaml` | `storico/` | `storico/` viene creato |
| Conoscenza | `LEGGIMI.md` | — | — |
| Modello o archivio | nessuno | prefisso `_` | mai adottata |

## Invarianti

1. **L'identità è il marcatore.** Il nome è cosmetica; `reparto_id` resta lo slug e non
   cambia quando la cartella viene rinumerata.
2. **Il nome di una cartella bot è il suo id.** `bots/strategia/` e `name: strategia` devono
   coincidere: il plugin lo verifica sigillando. I reparti, invece, si numerano liberamente.
3. **`_` e `.` sono riservati** (modelli `_copy`, `_old`, metadati del cloud): non si
   adottano, non si spostano, non si contano.
4. **Nessun livello più stretto di un padre condiviso.** I permessi si ereditano e non si
   restringono: ogni livello che deve essere più protetto è una **radice sorella**, non una
   sottocartella di una condivisione scrivibile.
5. **Il contenuto del reparto non è nostro.** `10-Reparti/<reparto>` è una cartella vuota
   affidata al reparto: non generiamo sottocartelle, non leggiamo i file, non li
   interpretiamo. Ci interessa solo che la cartella esista e sia la radice della
   condivisione scrivibile.
6. **La KB non vive in uno spazio personale.** La radice è una condivisione di reparto o un
   drive condiviso; mai il *My Drive* o la cartella personale di una persona.

## Radici di condivisione

Ogni riga è una condivisione; una cartella che le contiene tutte non si condivide mai.

| Cartella | A chi | Permessi |
|---|---|---|
| `01-Biblioteca/<NN-Reparto>` | gruppo del reparto | `1` lettura |
| `10-Reparti/<NN-Reparto>` | gruppo del reparto | `15` scrittura |
| `20-Operatori/<nome>` | la persona | `15` scrittura |
| `SETUP/`, `AGENTS.md` | tutti | `1` lettura |
| `20-Operatori` (contenitore) | solo IT | `1` lettura |

`01-Biblioteca` e `10-Reparti` **non** si condividono come contenitori: se lo facessi, chi
riceve un reparto vedrebbe tutti gli altri.

## Compatibilità con il layout attuale

Il plugin legge i reparti in due modi, e deve continuare a farlo:

- **attuale:** `<radice>/<Reparto>/_azienda_/reparto.yaml`
- **canonico:** `<radice>/<Reparto>/reparto.yaml` (dove `<radice>` è `01-Biblioteca`)

La scoperta è per contenuto, quindi le KB esistenti continuano a funzionare senza
migrazione. Le nuove nascono canoniche.

## Adozione automatica

`knowledge/adopt.py` (CLI: `python3 -m knowledge.adopt`) legge una cartella radice — per
esempio `~/Nextcloud` — e ricostruisce la KB canonica. Tre modalità:

```sh
python3 -m knowledge.adopt --root ~/Nextcloud --kb ~/Nextcloud/KB            # piano
python3 -m knowledge.adopt --root ~/Nextcloud --kb ~/Nextcloud/KB --apply    # esegue
python3 -m knowledge.adopt --kb ~/Nextcloud/KB --verify                      # controlla
```

**Cosa fa:** classifica ogni cartella dai marcatori, propone lo spostamento dei reparti
(anche nel layout attuale) in `01-Biblioteca`, degli operatori in `20-Operatori`, delle aree
di lavoro in `10-Reparti`; crea le cartelle mancanti; si ferma se la destinazione esiste.

**Cosa non fa, mai:**

- **Non sposta le cartelle di primo livello della radice.** Quasi sempre sono condivisioni
  ricevute: spostarle dal filesystem le sposta *per il proprietario* (su Google Drive è
  letteralmente lo stesso oggetto) e nei Drive condivisi non è nemmeno possibile. Per
  collocarle si usa il meccanismo del cloud: cartella predefinita delle condivisioni in
  Nextcloud (`share_folder`), «Aggiungi scorciatoia» su Drive e OneDrive.
- **Non tocca ciò che ha prefisso `_` o `.`**, non segue collegamenti simbolici, non
  sovrascrive nulla.
- **Non inventa contenuti**: se manca `SOUL.md` o `reparto.yaml`, lo segnala; non lo scrive.
- **Non interpreta il contenuto del reparto**: sposta ciò che trova accanto a `_azienda_`
  dentro `10-Reparti/<reparto>` così com'è, senza leggerlo né rinominarlo, e crea la
  cartella vuota quando non c'è nulla.
- **Non esegue nulla senza `--apply`**, e il piano è leggibile in JSON.

## Numerazione

- `NN-` con due cifre, `00`–`09` riservati al sistema, reparti da `01`.
- Se la cartella ha già un numero, si conserva; altrimenti si assegna il primo libero in
  ordine alfabetico di `reparto_id`.
- Il numero **non** fa parte dell'identità: rinumerare è sicuro, cambia solo la vista.

## Casi limite

| Caso | Comportamento |
|---|---|
| Cartella con `SKILL.md` ma senza `distribution.yaml` | non è un bot: è una skill sciolta, va segnalata |
| Bot fuori da un reparto | segnalato, non spostato: il reparto non si indovina |
| Due cartelle con lo stesso numero | conflitto segnalato, nessuna mossa |
| Reparto senza `bots/` | legittimo: la cartella viene creata vuota |
| Cartella senza marcatori | solo segnalata, mai mossa |
| File non ancora scaricati dal cloud | «non disponibile», classificazione rimandata |
| Nomi diversi solo per maiuscole | conflitto segnalato (i filesystem possono essere case-insensitive) |
| Cartelle create fuori dal client cloud | il client può dire «sincronizzato» con la cartella vuota: va resa **disponibile offline** prima di concludere qualcosa |

## Criteri di accettazione

1. `classify` riconosce i sei marcatori e non scambia una skill per un bot.
2. `plan` produce spostamenti solo dentro la KB, mai su figli diretti della radice.
3. `apply` è idempotente: rieseguito sullo stesso albero non fa danni.
4. `apply` non sovrascrive una destinazione esistente e non svuota una sorgente ambigua.
5. `verify` fallisce se un reparto della biblioteca non è leggibile dal plugin.
6. `_copy`, `_old` e le cartelle con prefisso `_` non compaiono mai nel piano.
