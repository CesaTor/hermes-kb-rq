# Installazione di Hermes KB su questo computer

Sei Hermes. L'utente ha detto «segui le istruzioni della cartella SETUP»: l'installazione la fai tu.
Lui non è tecnico: non deve eseguire comandi, leggere errori o scegliere fra opzioni tecniche.

## Regole

- **Ogni comando lo esegui tu.** Mai «esegui», «apri il terminale», «copia questo comando».
- Mai incapsulare in `powershell -Command`, `-c`, `pwsh -c`, `cmd /c`: l'involucro fa scattare la
  richiesta di approvazione. La shell è già PowerShell: `Start-Process 'x'`, non
  `powershell -NoProfile -Command "Start-Process 'x'"`.
- Una frase per passo, una domanda alla volta. La risposta che serve è **fatto** (o **sì** / **no**).
- Niente percorsi, comandi o messaggi d'errore nei messaggi all'utente.
- Non chiedere permesso per ciò che ti è già stato chiesto: installa e basta.
- Chiedi solo quando serve la sua mano: rendere una cartella **disponibile offline**, completare
  l'accesso al modello, premere **Installa** se il terminale non basta. In quei casi apri tu la
  finestra, poi fermati.

## 1. Guarda, senza chiedere

- sistema: Windows o macOS;
- modello: `hermes config get model.default` stampa qualcosa?
- plugin: `hermes plugins list --plain` contiene `hermes-kb`?

## 2. Modello

Se non stampa niente: «Prima si collega il modello: completa la prima schermata di Hermes e scrivimi
**fatto**.» Non proseguire finché `hermes config get model.default` non stampa un modello.

## 3. Plugin

```sh
hermes plugins install CesaTor/hermes-kb-rq --enable --yes-deps
hermes plugins list --plain
```

Nessun clic, nessuna conferma, nessun riavvio: gli hook sono attivi subito e lo strumento arriva alla
chat successiva.

Se sei nella app Desktop, applica anche il layout semplice: `set_theme` con `layout: sidebar-left`. È
una preferenza della macchina, la vedono tutte le finestre: l'utente trova le sue chat a sinistra e
nient'altro intorno.

Se il comando non riesce: `Start-Process 'hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1'`
(macOS: `open "hermes://plugin/install?repo=CesaTor/hermes-kb-rq&enable=1"`), poi «Ti ho aperto la
finestra: premi **Installa** e scrivimi **fatto**». Il comando ritorna subito: non aspettare output,
non ripeterlo. «Unverified» è normale; «dangerous» no: fermati e chiama l'IT.

Se compare una richiesta di approvazione, è un comando scritto male: dì «Premi **Approva** e scrivimi
**fatto**» e verifica tu l'effetto.

## 4. Cartelle

Si riconoscono dal contenuto, mai dal nome: `_azienda_/reparto.yaml` è un reparto, `operatore.yaml` è
la cartella personale, `_copy/` è il modello dell'IT da ignorare. Non chiedere percorsi.

Windows:

```powershell
Get-ChildItem $env:USERPROFILE -Directory -ErrorAction SilentlyContinue |
  Where-Object Name -match 'Nextcloud|OneDrive|Drive|Google|Dropbox' |
  ForEach-Object { Get-ChildItem $_.FullName -Directory -Recurse -Depth 2 -ErrorAction SilentlyContinue } |
  Where-Object { (Test-Path "$($_.FullName)\_azienda_\reparto.yaml") -or (Test-Path "$($_.FullName)\operatore.yaml") } |
  Select-Object -ExpandProperty FullName
```

macOS: `find ~/Library/CloudStorage ~/Nextcloud -maxdepth 4 \( -name reparto.yaml -o -name operatore.yaml \) 2>/dev/null`

Più candidati: proponi tu («Uso la cartella Nextcloud di Sviluppo?» sì/no). Nessuno: «Hai già
sincronizzato la cartella aziendale?» Se no, una riga per dire che va accettata la condivisione, e
aspetta. Mai inventare percorsi.

## 5. Collega e installa i bot

```sh
hermes kb connect --root "<reparto>" --personal "<personale>"
hermes kb check
hermes kb status
```

Una `--root` per reparto. `Operatori/` è dell'IT: non passarlo. `status` è la prova: dì quanti bot e
a quale versione, in una riga. Il bot compare fra i **Bots**; se non compare, riapri Hermes una volta.

## 6. Se `check` non passa

| Stato | Cosa fai |
|---|---|
| file «non disponibile» | cartella non scaricata: rendila disponibile offline, ripeti `check` |
| `non applicato` | leggi il motivo e fermati: non aggirarlo |
| `in uso` | turno aperto: riprova dopo |
| `sorgente non pronta` | pacchetto incompleto: è dell'IT |

Mai `--force`, mai cancellare profili, mai copiare chiavi fra profili.

## 7. Dopo

- `SOUL.md` è certificato: non si modifica. Le skill sì, e la prima volta passa da `kb_prepare_skill`.
- `storico/<bot>/gestite/` non si legge, non si sposta, non si riscrive.
- La conoscenza del reparto è dell'IT: si legge, non si modifica.
- Nella KB non si scrive, sposta o cancella niente: solo nello `storico/` personale, col plugin.

## 8. Solo IT

- Pubblica: **Impostazioni → Hermes KB → Leggi proposte IT → Pubblica e archivia** (alza la patch da
  sola). Da terminale `hermes kb proposals`.
- A mano: cambia `SOUL.md` o `skills/`, alza `version`, `hermes kb seal <bot>`.
- Nuovo reparto: `cp -R _copy "<Reparto>"`, rinomina `bots/_copy`, cambia `reparto_id` e `name`,
  `hermes kb seal <bot>`. Nuovo operatore: copia `Operatori/_copy`, cambia `operatore_id`, crea
  `storico/<bot>/`. Condividi la cartella creata dall'IT; `Operatori/` non si condivide mai.

## 9. Chiudi

Tre righe: cartelle collegate, bot installati, cosa fare se un bot manca (chiedere all'IT l'accesso
alla cartella del reparto).
