# Gates: Hermes KB v1

OWNS: **

Scope: plugin nativo, ciclo revisioni e release, demo Nextcloud con viste distinte.

- [x] G1: test riproducibili di catalogo, installazione, proposte e riallineamento
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: 55 test passed, 2026-12-18; include durata/revisioni fuori ordine, release incompleta, vista IT e contratto backend Desktop

- [x] G2: Hermes ufficiale carica il plugin e completa un ciclo nativo in un home temporaneo
  CHECK: python3 tests/native.py
  EXPECT: HERMES NATIVE PASS
  EVIDENCE: validate/doctor senza errori, 2 bot installati, hook reali, pubblicazione 1.0.1, memoria conservata; backend dashboard API (la pagina Desktop vive nel fork ReQurv One)

- [x] G3: le cartelle contengono esclusivamente i bot e gli spazi previsti
  CHECK: python3 tests/fixtures.py && python3 demo.py verify --kb "<KB>"
  EXPECT: NEXTCLOUD DEMO PASS
  EVIDENCE: doppione a due viste ricostruito in cartella temporanea da tests/fixtures.py; albero reale controllato con demo.py verify sulla KB condivisa (un solo account, permessi Nextcloud)

- [ ] G4: verifica Hermes Desktop e permessi reali con account Nextcloud separati
  EVIDENCE: pending; dopo demo locale occorrono un account operatore e condivisioni reali.

- [x] G5: una preparazione abbandonata non maschera la release successiva, una variante vera sopravvive
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: 19 test, 2026-12-03; test_an_abandoned_preparation_does_not_hide_a_release e test_a_real_variant_survives_a_release (D1 in DECISIONI.md)

- [x] G6: un bot occupato non blocca il turno e l’allineamento lo salta senza errore
  CHECK: python3 -m unittest discover -s tests -v && python3 tests/native.py
  EXPECT: HERMES NATIVE PASS
  EVIDENCE: test_a_busy_bot_is_not_a_blocked_bot e test_the_alignment_waits_for_an_open_turn; hook reali riesercitati su Hermes 0.23.4 (D2)

- [x] G7: il rumore del client cloud non invalida un pacchetto; i file inattesi sono nominati
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: test_cloud_metadata_is_not_part_of_the_package e test_an_unexpected_file_is_named (D4)

- [x] G8: gli stati documentati nel README coincidono con quelli che il codice produce
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: classe Documentation (D6)

- [x] G12: i bot si creano anche quando il plugin è installato nel profilo
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: test_workflow.PluginSource; trovato provando l'istanza pulita (D10)

- [x] G10: una cartella è riconosciuta dai suoi marcatori, non dal nome
  CHECK: python3 -m unittest discover -s tests -v
  EXPECT: /^OK$/m
  EVIDENCE: tests/test_adopt.py::Shape (reparto, bot, operatore, conoscenza, skill sciolta, vuota)

- [x] G11: lo script di adozione ricostruisce la KB reale e il plugin la legge
  CHECK: python3 -m knowledge.adopt --root <radice> --kb <radice>/KB --apply && python3 -m knowledge.adopt --kb <radice>/KB --verify
  EXPECT: "ok": true
  EVIDENCE: prova del 2026-12-03 su una copia completa della KB demo (46 file): 19 spostamenti pianificati, 28 operazioni applicate, 0 avvisi, `verify` ok con 4 reparti; il plugin legge `01-Biblioteca` e valida i 4 bot
  · nessuno spostamento da fuori la KB: le condivisioni ricevute restano in `manual` (D9)

- [x] G9: lint e CI su ogni push
  CHECK: ruff check . && python3 -m unittest discover -s tests
  EXPECT: All checks passed
  EVIDENCE: ruff.toml e .github/workflows/checks.yml, Python 3.11 e 3.13 (D7)
