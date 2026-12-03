---
name: sviluppo-rilascio
description: "Prepara una release: controlla test, versione, impronte e annuncio. Usare quando l’utente chiede di pubblicare o aggiornare un bot o il plugin."
---

# Rilascio di un bot o del plugin

## Quando usarla
Prima di pubblicare una nuova versione ai reparti. Non usarla per modifiche locali
di prova.

## Prima di iniziare
Sapere cosa cambia rispetto alla versione installata e chi deve riceverla.

## Passi
1. Esegui i test e la validazione: `python3 -m unittest discover -s tests`, `hermes plugins validate .`.
2. Controlla che non ci siano segreti o dati personali nei file pubblicati.
3. Aumenta la versione in `distribution.yaml` (patch per correzioni, minor per modifiche).
4. Sigilla il bot: `hermes kb seal <bot>`.
5. Verifica con `hermes kb check` che l’aggiornamento arrivi.
6. Annota cosa è cambiato e chi deve saperlo.

## Casi particolari
Se una release è già sigillata, non modificarla: crea la versione successiva.
Se la verifica fallisce, fermati e riporta l’errore così com’è.

## Azioni sensibili
Pubblicare una versione è un’azione verso tutti gli operatori: serve conferma esplicita.
