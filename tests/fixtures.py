"""Two throwaway KB views in a temp dir, for the tests only.

The real test bed is a single tree whose visibility is decided by Nextcloud
ACLs. This fixture builds what an operator's machine receives as a second root,
so capture, review and alignment can be exercised without a second account.
'seed' writes folders, 'exchange' simulates sharing: it changes no permissions.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo
from knowledge import files as fs
from knowledge import library as lib
from knowledge import revisions as rev

BOTS = {"Vendite": ("vendite", "vendite-preventivo"), "Marketing": ("marketing", "marketing-brief")}


def fake_cli(*args, selected=None):
    """A `hermes` CLI that writes back only what the code reads to verify itself.

    `enroll` checks the profile's config after enabling the plugin, so a stub that
    swallows the call would fail a check the real CLI satisfies.
    """
    if args[:2] == ("plugins", "enable"):
        path = lib.profile(selected) / "config.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        if "plugins:" not in text:
            path.write_text(f"{text}plugins:\n  enabled:\n    - hermes-kb\n", encoding="utf-8")


def area(root, title):
    return root / title / "_azienda_"


def seed(it, operator):
    for root in (it, operator):
        if not root.is_dir() or any(p.name != ".DS_Store" for p in root.iterdir()):
            raise fs.KBError(f"La demo richiede una cartella vuota: {root}.")
    for title, (bot, skill) in BOTS.items():
        base = area(it, title)
        folder = base / "bots" / bot
        dest = folder / "skills" / skill
        dest.mkdir(parents=True)
        (base / "reparto.yaml").write_text(f"reparto_id: {bot}\n", encoding="utf-8")
        (folder / "distribution.yaml").write_text(f'name: {bot}\nversion: "1.0.0"\ndescription: Bot {title} di prova\n', encoding="utf-8")
        (folder / "SOUL.md").write_text(f"# {title}\nProfilo dimostrativo. Non usare dati reali.\n", encoding="utf-8")
        text = "Prepara un preventivo interno in tre punti." if bot == "vendite" else "Prepara un brief interno con pubblico, obiettivo e messaggio."
        header = f"---\nname: {skill}\ndescription: {text}\n---\n\n# Procedura demo\n\n{text}\n"
        (dest / "SKILL.md").write_text(header + "Non inviare o pubblicare nulla.\n", encoding="utf-8")
        fs.save(folder / "release.json", {"version": "1.0.0", "files": fs.inventory(folder)})
        knowledge = base / "conoscenza"
        knowledge.mkdir()
        (knowledge / "processo-demo.md").write_text(f"---\ntype: processo\ntitle: Processo demo {title}\n---\n\n# Processo demo\n\n{text}\n", encoding="utf-8")
        (base.parent / "Documenti").mkdir()
        (base.parent / "Documenti" / "Esempio.md").write_text("# Documento di prova\n\nSolo dati fittizi.\n", encoding="utf-8")
    for root in (it / "Operatori" / "Martina", operator / "Martina"):
        for _, (bot, _) in BOTS.items():
            for kind in ("skills", "gestite"):
                (root / "storico" / bot / kind).mkdir(parents=True)
        (root / "operatore.yaml").write_text("operatore_id: martina\n", encoding="utf-8")
    for title in BOTS:
        shutil.copytree(it / title, operator / title)
    demo.verify(it, operator / "Martina")


def carry(source, target):
    files = fs.inventory(source)
    if target.exists():
        if fs.inventory(target) != files:
            raise fs.KBError(f"Copia di prova divergente: {target}. Non sovrascritta.")
        return
    with fs.staging(target) as stage:
        fs.copy_files(source, stage, files)
        if fs.inventory(stage) != files:
            raise fs.KBError("La sorgente è cambiata durante la copia.")


def sync_tree(source, target):
    """Mirror a published bot the way the cloud would: replace the folder, never merge."""
    files = fs.inventory(source)
    staging = target.with_name(f".{target.name}.sync")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    fs.copy_files(source, staging, files)
    if fs.inventory(staging) != fs.inventory(source):
        raise fs.KBError(f"Copia non riuscita: {target}.")
    old = target.with_name(f".{target.name}.old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        target.rename(old)
    staging.rename(target)
    shutil.rmtree(old, ignore_errors=True)


def exchange(it, operator, name="Martina"):
    p = operator / name
    q = it / "Operatori" / name
    who = lib.operator_id(p)
    if who != lib.operator_id(q) or who != name.lower():
        raise fs.KBError(f"Le due viste di {name} non corrispondono.")
    pairs = [(title, bot) for title, area in demo.departments(it).items()
             for bot in lib.bot_folders({"roots": [str(area.parent)]})]
    for title, bot in pairs:
        a, b = rev.history(p, bot), rev.history(q, bot)
        lib.release(it / title / "_azienda_" / "bots" / bot, bot)
        sync_tree(it / title / "_azienda_" / "bots" / bot, operator / title / "_azienda_" / "bots" / bot)
        for skill in fs.directories(b / "gestite"):
            for done in fs.directories(skill):
                rev.valid_closure(done, "martina", bot, skill.name)
                carry(done, a / "gestite" / skill.name / done.name)
        for skill in fs.directories(a / "skills"):
            closed = {v for d in rev.decisions(p, "martina", bot, skill.name) for v in d["covered"]}
            for copy in fs.directories(skill):
                rev.revision(copy, "martina", bot, skill.name)
                if copy.name not in closed:
                    carry(copy, b / "skills" / skill.name / copy.name)
    print("Scambio demo completato. Nessun permesso Nextcloud modificato.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hermes-kb-fixture-") as name:
        root = Path(name)
        it, operator = root / "KB", root / "operatore"
        it.mkdir()
        operator.mkdir()
        seed(it, operator)
        demo.verify(it, operator / "Martina")
        print("NEXTCLOUD DEMO PASS")
