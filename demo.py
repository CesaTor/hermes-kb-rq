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
        folder = base / "bots" / bot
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


def departments(base):
    return {p.parent.name: p for p in base.glob("*/_azienda_")
            if not p.parent.name.startswith(("_", ".")) and (p / "reparto.yaml").is_file()}


def templates(kb):
    """Copy the IT templates into a KB without overwriting an existing one."""
    source = Path(__file__).resolve().parent / "templates"
    kb = Path(kb)
    for item in (source / "_copy", source / "Operatori" / "_copy", source / "SETUP", source / "AGENTS.md"):
        target = kb / item.relative_to(source)
        if target.exists():
            print(f"già presente: {target}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if item.is_dir():
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
        print(f"creato: {target}")


def verify(it, operator, name="Martina"):
    for base in (it, operator):
        found = lib.bot_folders({"roots": [str(base)]})
        assert found, "nessun bot pubblicato"
        for path in found.values():
            chosen, _, _, issues = lib.current(path)
            assert chosen and not issues, issues
    who = name.lower()
    assert lib.operator_id(it / "Operatori" / name) == lib.operator_id(operator / name) == who
    assert (it / "Operatori").is_dir() and not (operator / "Operatori").exists()
    assert {p.name for p in operator.iterdir() if not p.name.startswith((".", "_"))} == set(departments(it)) | {name}
    for bot in lib.bot_folders({"roots": [str(it)]}):
        for base in (it / "Operatori" / name, operator / name):
            assert all((base / "storico" / bot / stage).is_dir() for stage in ("skills", "gestite")), (bot, base)
    print("NEXTCLOUD DEMO PASS")


def scaffold(name, kb=CLOUD / "KB", root_level=False):
    """Create the operator folder with operatore.yaml and a storico for every bot."""
    base = Path(kb)
    fs.slug(name)
    folder = base / name if root_level else base / "Operatori" / name
    (folder / "storico").mkdir(parents=True, exist_ok=True)
    marker = folder / "operatore.yaml"
    if marker.exists() and marker.read_text().strip() != f"operatore_id: {name}":
        raise fs.KBError(f"{marker} indica un altro operatore; non lo sovrascrivo.")
    marker.write_text(f"operatore_id: {name}\n", encoding="utf-8")
    for bot in lib.bot_folders({"roots": [str(p.parent) for p in departments(base).values()]}):
        for stage in ("skills", "gestite"):
            (folder / "storico" / bot / stage).mkdir(parents=True, exist_ok=True)
    print(f"Operatori/{name} pronta: condividila con l’utente (lettura e scrittura).")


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
    pairs = [(title, bot) for title, area in departments(it).items()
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["seed", "verify", "exchange", "scaffold", "templates"])
    parser.add_argument("name", nargs="?", help="operatore, per scaffold/exchange/verify")
    parser.add_argument("--kb", default=CLOUD / "KB", type=Path)
    parser.add_argument("--it", default=CLOUD / "KB", type=Path)
    parser.add_argument("--operator", default=CLOUD / "KB_OPERATOR", type=Path)
    parser.add_argument("--root-level", action="store_true", help="cartella personale alla radice (vista operatore)")
    args = parser.parse_args()
    name = args.name or "Martina"
    if args.action == "templates":
        templates(args.kb)
    elif args.action == "scaffold":
        if not args.name:
            parser.error("scaffold richiede il nome dell’operatore")
        scaffold(args.name, args.kb, args.root_level)
    elif args.action == "seed":
        seed(args.it, args.operator)
    elif args.action == "verify":
        verify(args.it, args.operator, name)
    else:
        exchange(args.it, args.operator, name)
