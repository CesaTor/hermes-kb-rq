# Gates: Hermes KB v1

OWNS: **

Scope: plugin nativo, ciclo revisioni e release, demo Nextcloud con viste distinte.

- [x] G1: test riproducibili di catalogo, installazione, proposte e riallineamento
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: 7 tests passed, 2026-12-03, macOS 15, Python 3.13; include durata/revisioni fuori ordine, release incompleta e contratto backend Desktop

- [x] G2: Hermes ufficiale carica il plugin e completa un ciclo nativo in un home temporaneo
  CHECK: python3 tests/native.py
  EXPECT: HERMES NATIVE PASS
  EVIDENCE: validate/doctor senza errori, 2 bot installati, hook reali, pubblicazione 1.0.1, memoria conservata, rendering Desktop con React

- [x] G3: le viste Nextcloud contengono esclusivamente i bot e gli spazi previsti
  CHECK: python3 tests/fixtures.py
  EXPECT: NEXTCLOUD DEMO PASS
  EVIDENCE: KB e KB_OPERATOR popolate il 2026-12-03 su demo201.compose.itservicenet.net

- [ ] G4: verifica Hermes Desktop e permessi reali con account Nextcloud separati
  EVIDENCE: pending; dopo demo locale occorrono un account operatore e condivisioni reali.
