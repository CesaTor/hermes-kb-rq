import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge import adopt
from knowledge import library as lib


def bot_package(folder: Path, name: str, skill: str) -> None:
    (folder / "skills" / skill).mkdir(parents=True)
    (folder / "distribution.yaml").write_text(f'name: {name}\nversion: "1.0.0"\ndescription: Di prova\n', encoding="utf-8")
    (folder / "SOUL.md").write_text(f"# SOUL — {name}\n", encoding="utf-8")
    (folder / "skills" / skill / "SKILL.md").write_text(
        f'---\nname: {skill}\ndescription: "Di prova"\n---\n\n# Prova\n\nTesto.\n', encoding="utf-8")
    files = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in sorted(folder.rglob("*")) if p.is_file() and p.name != "release.json"}
    (folder / "release.json").write_text(json.dumps({"version": "1.0.0", "files": files}, indent=2, sort_keys=True),
                                         encoding="utf-8")


def legacy_reparto(folder: Path, ident: str, bot: str, content: str = "") -> None:
    area = folder / "_azienda_"
    area.mkdir(parents=True)
    (area / "reparto.yaml").write_text(f"reparto_id: {ident}\n", encoding="utf-8")
    (area / "conoscenza").mkdir()
    (area / "conoscenza" / "LEGGIMI.md").write_text("# Conoscenza\n", encoding="utf-8")
    bot_package(area / "bots" / bot, bot, f"{ident}-priorita")
    if content:
        (folder / content).mkdir()
        (folder / content / "nota.md").write_text("# roba loro\n", encoding="utf-8")


class Shape(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_markers_decide_the_identity(self):
        legacy = self.root / "Strategia"
        legacy_reparto(legacy, "strategia", "strategia")
        operator = self.root / "marco"
        (operator / "storico").mkdir(parents=True)
        (operator / "operatore.yaml").write_text("operatore_id: marco\n", encoding="utf-8")
        bot = self.root / "bot-sciolto"
        bot_package(bot, "vendite", "vendite-preventivo")
        skill = self.root / "skill-sciolta"
        skill.mkdir()
        (skill / "SKILL.md").write_text('---\nname: x\n---\n', encoding="utf-8")
        self.root.joinpath("vuota").mkdir()

        self.assertEqual(adopt.kind(legacy)[0], "reparto-legacy")
        self.assertEqual(adopt.kind(legacy / "_azienda_" / "bots" / "strategia")[0], "bot")
        self.assertEqual(adopt.kind(operator)[0], "operatore")
        self.assertEqual(adopt.kind(bot)[0], "bot")
        self.assertEqual(adopt.kind(skill)[0], "skill")
        self.assertEqual(adopt.kind(self.root / "vuota")[0], "sconosciuto")


class Adopt(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.kb = self.root / "KB"
        legacy_reparto(self.kb / "Strategia", "strategia", "strategia", content="Preventivi")
        legacy_reparto(self.root / "Marketing", "marketing", "marketing")
        (self.kb / "AGENTS.md").write_text("# Hermes KB\n", encoding="utf-8")
        (self.kb / "SETUP").mkdir()
        (self.kb / "SETUP" / "AGENTS.md").write_text("# setup\n", encoding="utf-8")
        (self.kb / "Operatori" / "marco" / "storico").mkdir(parents=True)
        (self.kb / "Operatori" / "marco" / "operatore.yaml").write_text("operatore_id: marco\n", encoding="utf-8")
        (self.kb / "Operatori" / "_copy").mkdir()
        (self.kb / "Operatori" / "_copy" / "operatore.yaml").write_text("operatore_id: da-sostituire\n", encoding="utf-8")
        (self.kb / "_copy").mkdir()
        (self.kb / "_copy" / "reparto.yaml").write_text("reparto_id: _copy\n", encoding="utf-8")

    def test_plan_moves_only_inside_the_kb(self):
        result = adopt.plan(self.root, self.kb)
        self.assertTrue(all(not move["from"].startswith("Marketing") for move in result["moves"]))
        self.assertTrue(all(move["to"].startswith("KB/") for move in result["moves"]))
        self.assertEqual([item["from"] for item in result["manual"]], ["Marketing"])
        self.assertFalse(any("_copy" in json.dumps(entry) for entry in result["moves"] + result["creates"]))

    def test_plan_maps_the_current_layout_to_the_canonical_one(self):
        result = adopt.plan(self.root, self.kb)
        targets = {move["to"] for move in result["moves"]}
        library = next(t for t in targets if t.endswith("-Strategia/bots"))
        self.assertTrue(library.startswith("KB/01-Biblioteca/"), library)
        self.assertTrue(any(t.endswith("-Strategia/reparto.yaml") for t in targets))
        # Whatever the reparto keeps belongs to it and moves as it is.
        self.assertTrue(any(t.endswith("-Strategia/Preventivi") and t.startswith("KB/10-Reparti/") for t in targets))
        self.assertIn("KB/20-Operatori/marco", targets)

    def test_the_work_area_is_created_empty_and_never_filled_by_us(self):
        adopt.apply(adopt.plan(self.root, self.kb))
        work = next(p for p in (self.kb / "10-Reparti").iterdir() if p.name.endswith("-Strategia"))
        self.assertEqual(sorted(p.name for p in work.iterdir()), ["Preventivi"])
        self.assertFalse((work / "Documenti").exists())

    def test_apply_builds_a_kb_the_plugin_can_read(self):
        result = adopt.plan(self.root, self.kb)
        adopt.apply(result)
        outcome = adopt.verify(self.kb)
        self.assertTrue(outcome["ok"], outcome["problems"])
        self.assertEqual(outcome["reparti"], ["strategia"])
        self.assertFalse((self.kb / "Strategia" / "_azienda_").exists())

    def test_apply_is_idempotent(self):
        adopt.apply(adopt.plan(self.root, self.kb))
        again = adopt.plan(self.root, self.kb)
        self.assertEqual([m for m in again["moves"] if m["to"].startswith("KB/01-Biblioteca")], [])
        adopt.apply(again)

    def test_an_existing_destination_is_not_overwritten(self):
        result = adopt.plan(self.root, self.kb)
        move = next(m for m in result["moves"] if m["to"].endswith("reparto.yaml"))
        target = self.kb.parent / move["to"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("reparto_id: altro\n", encoding="utf-8")
        outcome = adopt.apply({**result, "moves": [move], "creates": []})
        self.assertEqual(len(outcome["skipped"]), 1)
        self.assertIn("altro", target.read_text(encoding="utf-8"))


class Layouts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_both_layouts_are_discovered(self):
        legacy = self.root / "attuale"
        legacy.mkdir()
        legacy_reparto(legacy / "Sviluppo", "sviluppo", "sviluppo")
        canonical = self.root / "canonica"
        area = canonical / "01-Strategia"
        area.mkdir(parents=True)
        (area / "reparto.yaml").write_text("reparto_id: strategia\n", encoding="utf-8")
        bot_package(area / "bots" / "strategia", "strategia", "strategia-priorita")

        found = lib.departments([str(legacy), str(canonical)])
        self.assertEqual(sorted(found), ["strategia", "sviluppo"])
        bots = lib.bot_folders({"roots": [str(canonical)]})
        self.assertEqual(sorted(bots), ["strategia"])
        _source, version, _contents, issues = lib.current(bots["strategia"])
        self.assertFalse(issues, issues)
        self.assertEqual(version, "1.0.0")


if __name__ == "__main__":
    unittest.main()
