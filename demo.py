"""Synthetic Nextcloud fixtures. 'exchange' simulates sharing, not ACLs or remote sync."""

import argparse
import shutil
from pathlib import Path

from knowledge import files as fs, library as lib, revisions as rev

CLOUD = Path.home() / "Library/CloudStorage/Nextcloud-demo201.compose.itservicenet.net-Cesare"
BOTS = {"Vendite": ("vendite", "vendite-preventivo"), "Marketing": ("marketing", "marketing-brief")}


def area(root, title):
    return root / title / "_azienda_"


def seed(it, operator):
    for root in (it, operator):
        if not root.is_dir() or any(p.name != ".DS_Store" for p in root.iterdir()):
            raise fs.KBError(f"La demo richiede una cartella vuota: {root}.")
    for title, (bot, skill) in BOTS.items():
        base = area(it, title)
        folder = base / "bots" / bot / "releases" / "1.0.0"
        dest = folder / "skills" / skill
        dest.mkdir(parents=True)
        (base / "reparto.yaml").write_text(f"reparto_id: {bot}\n", encoding="utf-8")
        (folder / "distribution.yaml").write_text(f'name: {bot}\nversion: "1.0.0"\ndescription: Bot {title} di prova\n', encoding="utf-8")
        (folder / "SOUL.md").write_text(f"# {title}\nProfilo dimostrativo. Non usare dati reali.\n", encoding="utf-8")
        text = "Prepara un preventivo interno in tre punti." if bot == "vendite" else "Prepara un brief interno con pubblico, obiettivo e messaggio."
        (dest / "SKILL.md").write_text(f"---\nname: {skill}\ndescription: {text}\n---\n\n# Procedura demo\n\n{text}\nNon inviare o pubblicare nulla.\n", encoding="utf-8")
        fs.save(folder / "release.json", {"files": fs.inventory(folder)})
        knowledge = base / "conoscenza"
        knowledge.mkdir()
        (knowledge / "processo-demo.md").write_text(f"---\ntype: processo\ntitle: Processo demo {title}\n---\n\n# Processo demo\n\n{ text }\n", encoding="utf-8")
        (base.parent / "Documenti").mkdir()
        (base.parent / "Documenti" / "Esempio.md").write_text("# Documento di prova\n\nSolo dati fittizi.\n", encoding="utf-8")
    for root in (it / "Operatori" / "Martina", operator / "Martina"):
        for _, (bot, _) in BOTS.items():
            for kind in ("skills", "gestite"):
                (root / "storico" / bot / kind).mkdir(parents=True)
        (root / "operatore.yaml").write_text("operatore_id: martina\n", encoding="utf-8")
    for title in BOTS:
        shutil.copytree(it / title, operator / title)
    verify(it, operator)


def verify(it, operator):
    expected = {b for b, _ in BOTS.values()}
    for base in (it, operator):
        found = lib.bot_folders({"roots": [str(base)]})
        assert set(found) == expected, found
        for path in found.values():
            chosen, _, issues = lib.latest(path)
            assert chosen and not issues, issues
    assert lib.operator_id(it / "Operatori" / "Martina") == lib.operator_id(operator / "Martina") == "martina"
    assert (it / "Operatori").is_dir() and not (operator / "Operatori").exists()
    assert {p.name for p in operator.iterdir() if not p.name.startswith(".")} == {*BOTS, "Martina"}
    for _, (bot, _) in BOTS.items():
        for base in (it / "Operatori" / "Martina", operator / "Martina"):
            assert all((base / "storico" / bot / stage).is_dir() for stage in ("skills", "gestite"))
    print("NEXTCLOUD DEMO PASS")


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


def exchange(it, operator):
    p = operator / "Martina"
    q = it / "Operatori" / "Martina"
    if lib.operator_id(p) != "martina" or lib.operator_id(q) != "martina":
        raise fs.KBError("La demo è disponibile solo per le due viste di Martina.")
    for title, (bot, _) in BOTS.items():
        a, b = rev.history(p, bot), rev.history(q, bot)
        for ver in fs.directories(area(it, title) / "bots" / bot / "releases"):
            lib.release(ver, bot, ver.name)
            carry(ver, area(operator, title) / "bots" / bot / "releases" / ver.name)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["seed", "verify", "exchange"])
    parser.add_argument("--it", default=CLOUD / "KB", type=Path)
    parser.add_argument("--operator", default=CLOUD / "KB_OPERATOR", type=Path)
    args = parser.parse_args()
    {"seed": seed, "verify": verify, "exchange": exchange}[args.action](args.it, args.operator)
