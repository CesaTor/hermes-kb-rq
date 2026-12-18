"""Contratto della composizione, senza gateway e senza credenziali."""

import unittest
from importlib import import_module
from unittest.mock import patch


class Composizione(unittest.TestCase):
    def test_alias_dinamici_ed_eccezioni_per_bot(self):
        from knowledge import library
        self.assertTrue(hasattr(library, "hybrid"), "Manca la composizione nel plugin")
        engine = import_module("knowledge.hybrid")
        rules = {"comuni": ["testi"], "ruoli": {"staff": ["crm", "offerte"]},
                 "bots": {"vendite": {"reparto": "sales", "base": ["listino"]},
                          "eventi": {"reparto": "sales"}}}
        requests = {"vendite": {"ruoli": ["staff"], "aggiungi": ["fiere"], "escludi": ["crm"]}, "eventi": {}}
        result = engine.compose(rules, requests)
        self.assertEqual(result["vendite"]["skills"], ["fiere", "listino", "offerte", "testi"])
        self.assertEqual(result["eventi"]["skills"], ["testi"])
        rules["ruoli"]["staff"].append("lead")
        self.assertIn("lead", engine.compose(rules, requests)["vendite"]["skills"])

class Distribuzione(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        import hybrid_data as data

        from knowledge import library as lib

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.lib, self.data = lib, data
        self.enterContext(patch.object(lib, "config_path", return_value=self.base / "pc-config.yaml"))
        data.seed(self.base)

    def test_solo_competenze_assegnate_e_nessun_altro_bot(self):
        self.assertTrue(hasattr(self.lib.hybrid, "plan"), "Il motore non risolve le radici")
        for person, expected in [("ada", ["demo-crm", "demo-fiere", "demo-listino", "demo-testi"]),
                                 ("bruno", ["demo-kpi", "demo-listino", "demo-privata", "demo-testi"])]:
            plan = self.lib.hybrid.plan(*self.data.paths(self.base, person))
            self.assertEqual(list(plan["bots"]), ["vendite"])
            self.assertEqual(sorted(plan["bots"]["vendite"]["skills"]), expected)

    def test_confini_e_integrita(self):
        engine = self.lib.hybrid
        roots, ro, rw = self.data.paths(self.base, "ada")
        with self.assertRaisesRegex(ValueError, "annidate"):
            engine.plan([*roots, str(self.base)], ro, rw)
        with self.assertRaisesRegex(ValueError, "altro operatore"):
            engine.plan(roots, ro, self.data.paths(self.base, "bruno")[2])
        with self.assertRaisesRegex(ValueError, "Biblioteca"):
            engine.plan(roots[1:], ro, rw)
        self.data.skill(self.base / "ada/Profilo", "demo-crm")
        self.data.seal(self.base / "ada/Profilo")
        with self.assertRaisesRegex(ValueError, "ambigua"):
            engine.plan(roots, ro, rw)
        (self.base / "Comune/skills/demo-testi/SKILL.md").write_text("alterazione", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "incompleta"):
            engine.plan(roots, ro, rw)

    def test_schede_solo_da_raccolte_del_bot(self):
        engine = self.lib.hybrid
        self.assertTrue(hasattr(engine, "read_card"), "Manca la lettura delle schede")
        state = engine.plan(*self.data.paths(self.base, "ada"))["bots"]["vendite"]
        self.assertIn("prima edizione", engine.read_card(state, "sales", "guida"))
        for area, name in [("altro", "guida"), ("sales", "../guida"), ("sales", "link")]:
            if name == "link":
                (self.base / "Vendite/conoscenza/link.md").symlink_to(self.base / "Comune/conoscenza/guida.md")
            with self.assertRaises(ValueError):
                engine.read_card(state, area, name)

    def test_schede_di_reparto_separate_con_entrambe_le_radici_presenti(self):
        engine = self.lib.hybrid
        for person, bot, own, other in [("ada", "vendite", "sales", "acquisti"),
                                        ("bruno", "vendite", "sales", "acquisti"),
                                        ("carla", "acquisti", "acquisti", "sales")]:
            with self.subTest(person=person):
                roots, ro, rw = self.data.paths(self.base, person)
                self.assertEqual(set(self.lib.departments(roots)), {"sistema", own, other})
                bots = engine.plan(roots, ro, rw)["bots"]
                self.assertEqual(list(bots), [bot])
                state = bots[bot]
                self.assertEqual(set(state["knowledge"]), {"sistema", own})
                for area in ("sistema", own):
                    self.assertEqual(engine.read_card(state, area, "guida"), f"Guida {area}: prima edizione")
                with self.assertRaisesRegex(ValueError, "Raccolta non assegnata"):
                    engine.read_card(state, other, "guida")

    def test_revisione_monotona(self):
        engine = self.lib.hybrid
        prev = engine.plan(*self.data.paths(self.base, "ada"))
        for changes in ({"operator": "bruno"}, {"revision": 0}, {"manifest": {}}):
            with self.assertRaises(ValueError):
                engine.check_revision(prev, dict(prev, **changes))

    def test_esito_privato_non_chiude_una_variante_successiva(self):
        from unittest.mock import patch

        from knowledge import files as fs
        from knowledge import revisions as rev

        engine = self.lib.hybrid
        self.assertTrue(hasattr(engine, "archive"), "Manca la chiusura privata")
        roots, ro, rw = self.data.paths(self.base, "ada")
        bot, skill = "vendite", "demo-crm"
        cfg = {"operator": "ada", "personal": rw, "assignment": ro, "roots": roots}
        with patch.object(self.lib, "root", return_value=self.base / "pc"), patch.object(self.lib, "connection", return_value=cfg):
            spec = engine.plan(roots, ro, rw)["bots"][bot]
            view = engine.materialize(self.lib.store(bot), spec["skills"])
            state = {"version": "1.0.0", "view": view.name, "revision": 1}
            fs.save(self.lib.store(bot) / "profile.json", state)
            rev.prepare(bot, skill, state)
            active = rev.active(bot, skill) / "SKILL.md"
            for i in [1, 2]:
                active.write_text(active.read_text(encoding="utf-8") + f"\nNuova {i}", encoding="utf-8")
                rev.capture(cfg, bot, skill, state)
                if i == 1:
                    first = rev.heads(bot)[skill]
            last = rev.heads(bot)[skill]
            archive = self.base / "SoloIT"
            archive.mkdir()
            engine.archive(cfg, archive, bot, skill, first)
            rev.flush(cfg, bot, state)
            self.assertTrue(active.exists())
            self.assertEqual(rev.heads(bot)[skill], last)
            self.assertTrue((archive / "ada" / bot / skill / first / "SKILL.md").is_file())
            engine.archive(cfg, archive, bot, skill, last)
            rev.flush(cfg, bot, state)
            self.assertFalse(active.exists())
            self.assertFalse((self.base / "ada/Deposito/storico/vendite/gestite").exists())
            self.assertEqual(len(list((self.base / "ada/Profilo/esiti").glob("*.json"))), 2)
            engine.plan(roots, ro, rw)

    def variante_revocata(self):
        import json
        from unittest.mock import patch

        from knowledge import files as fs
        from knowledge import revisions as rev

        lib, bot, skill = self.lib, "vendite", "demo-crm"
        self.enterContext(patch.object(lib, "root", return_value=self.base / "pc"))
        self.enterContext(patch.object(lib, "provision", return_value="allineato"))
        config = lib.profile(bot) / "config.yaml"

        def set_view(command, action, key, value, *, selected):
            self.assertEqual((command, action, key, selected), ("config", "set", "skills.external_dirs", bot))
            fs.save(config, {"skills": {"external_dirs": json.loads(value)}})

        self.enterContext(patch.object(lib, "run", side_effect=set_view))
        cfg = lib.hybrid.connect(*self.data.paths(self.base, "ada"))["connection"]
        fs.save(lib.store(bot) / "profile.json", {"version": "1.0.0"})
        fs.save(config, {})
        self.assertEqual(lib.hybrid.align(cfg)["results"][0]["revisione"], 1)
        rev.prepare(bot, skill, lib.managed(bot))
        active = rev.active(bot, skill) / "SKILL.md"
        active.write_text(active.read_text(encoding="utf-8") + "\nProposta", encoding="utf-8")
        rules = dict(self.data.RULES, ruoli={"staff": ["demo-lead"]})
        self.data.publish(self.base, "ada", rules, 2)
        return cfg, bot, skill, active

    def test_revoca_senza_esito_conserva_e_consegna_la_modifica(self):
        from knowledge import revisions as rev

        cfg, bot, skill, active = self.variante_revocata()
        before = self.lib.managed(bot)
        row = self.lib.hybrid.align(cfg)["results"][0]
        self.assertEqual(row["status"], "non applicato")
        self.assertIn("revisione IT", row["error"])
        self.assertEqual(self.lib.managed(bot), before)
        self.assertIn("Proposta", active.read_text(encoding="utf-8"))
        self.assertIn(skill, rev.heads(bot))
        sent = rev.history(cfg["personal"], bot) / "skills" / skill / rev.heads(bot)[skill]
        self.assertEqual((sent / "SKILL.md").read_bytes(), active.read_bytes())

    def test_revoca_con_esito_chiude_solo_la_revisione_esatta(self):
        from knowledge import revisions as rev

        cfg, bot, skill, active = self.variante_revocata()
        engine = self.lib.hybrid
        rev.capture(cfg, bot, skill, self.lib.managed(bot))
        vault = self.base / "SoloIT"
        vault.mkdir()
        first = rev.heads(bot)[skill]
        engine.archive(cfg, vault, bot, skill, first)
        active.write_text(active.read_text(encoding="utf-8") + "\nSuccessiva", encoding="utf-8")
        rev.capture(cfg, bot, skill, self.lib.managed(bot))
        last = rev.heads(bot)[skill]
        self.assertNotEqual(first, last)
        self.assertEqual(engine.align(cfg)["results"][0]["status"], "non applicato")
        self.assertIn("Successiva", active.read_text(encoding="utf-8"))
        self.assertEqual(rev.heads(bot)[skill], last)
        engine.archive(cfg, vault, bot, skill, last)
        row = engine.align(cfg)["results"][0]
        self.assertEqual(row["status"], "aggiornato")
        self.assertEqual(row["revisione"], 2)
        self.assertFalse(active.parent.exists())
        self.assertNotIn(skill, rev.heads(bot))
        view = self.lib.official(bot, self.lib.managed(bot))
        self.assertFalse((view / skill).exists())
        self.assertTrue((view / "demo-lead/SKILL.md").is_file())

    def test_non_tornare_implicitamente_al_catalogo_completo(self):
        from unittest.mock import patch

        roots, ro, rw = self.data.paths(self.base, "ada")
        with patch.object(self.lib, "root", return_value=self.base / "pc"), patch.object(self.lib, "config_path", return_value=self.base / "test.yaml"):
            self.lib.hybrid.connect(roots, ro, rw)
            with self.assertRaisesRegex(ValueError, "usa --kb"):
                self.lib.connect(roots, personal=rw)
