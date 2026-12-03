# Add-on v2 — Capi reparto

**In standby.** Non è un requisito della demo né della v1. Nella v1 solo l’IT revisiona, archivia, pubblica e cura la conoscenza. Il [PRD](PRD.md) e la [specifica](SPECIFICA.md) descrivono il perimetro da costruire adesso.

## Delega già definita

- Ogni reparto può avere **uno o più capi reparto**. L’IT continua ad avere tutti gli accessi e a poter eseguire le stesse operazioni su tutti i reparti.
- Il capo riceve un **profilo Hermes di gestione dedicato al proprio reparto**, per esempio `vendite-gestione`, in una condivisione separata da quella del bot operativo. Il profilo mette a disposizione le skill per la gestione della conoscenza OKF e la revisione delle proposte.
- Il capo può **leggere e scrivere l’OKF**, consultare e archiviare le proposte, e **pubblicare direttamente** una modifica ufficiale nel proprio reparto. Non serve un’approvazione obbligatoria dell’IT. Formato, sicurezza degli script e funzionamento vanno verificati prima di pubblicare, indipendentemente da chi pubblica.
- L’IT può usare un gruppo del gestore documentale, ad esempio `Responsabili Vendite`, per assegnare le condivisioni e i permessi. Il bot mostra le azioni disponibili: **non concede accessi**. Non serve una seconda anagrafica o un elenco di ruoli nel plugin.

## Come circoscrivere le proposte

Conta **il bot modificato**, non il reparto a cui appartiene la persona. Martina può usare sia Vendite sia Marketing: il capo Vendite vede le revisioni per `vendite`, non quelle per `marketing`, e non ha bisogno di accedere alla cartella `Operatori/`. La proposta mantiene un solo originale; visibilità del nome dell’autore ed eventuali contatti seguono le regole aziendali.

Il capo vede l’ultima revisione per operatore, bot e skill. La chiusura archivia quella revisione e le precedenti che sostituisce, non eventuali modifiche successive. Restano valide le regole v1: nessuno stato di revisione, nessun registro del merito, `gestite/` come archivio e versione minima solo se il riallineamento deve attendere una pubblicazione.

## Organizzazione da decidere in v2

Il percorso v1 `Operatori/<operatore>/storico/<bot>/{skills,gestite}` è il punto di partenza, non un impegno sulla topologia v2. Si era ipotizzato di condividere al capo **solo** `storico/<bot>/` di ciascun autore, lasciando intatte le altre cartelle. Non duplica i file, ma richiede molte condivisioni e funziona solo se il cloud consente al capo di archiviare senza vedere altri storici o elevare i permessi dell’operatore su `gestite/`. **Non predisporlo nella v1.** L’alternativa di riorganizzare tutti gli storici prima per bot e poi per operatore non è stata scelta.

Quando si riprende la v2, provare le ACL con account reali: un capo può leggere, archiviare e pubblicare nel proprio reparto, non in un altro; un operatore non vede lo storico altrui né può scrivere in `gestite/`; l’IT mantiene accesso completo. Se le ACL non lo consentono senza moltiplicare condivisioni, rivalutare il flusso prima di implementarlo: non sostituire i permessi del cloud con un filtro del plugin.
