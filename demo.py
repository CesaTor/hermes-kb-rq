"""Comandi IT sulla KB reale: modelli, cartella operatore e controllo struttura.

Le due viste sono un doppione solo nei test (tests/fixtures.py, in una cartella
temporanea): sulla KB reale ogni utente vede le cartelle che il cloud condivide.
"""

import argparse
import shutil
from pathlib import Path

from knowledge import files as fs
from knowledge import library as lib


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


def verify(kb, operator: str | Path = ""):
    """Check a KB tree as each user actually receives it: bots sealed, storico present."""
    kb = Path(kb)
    bots = lib.bot_folders({"roots": [str(kb)]})
    if not bots:
        raise fs.KBError(f"Nessun bot pubblicato in {kb}.")
    for name, folder in sorted(bots.items()):
        source, version, _, issues = lib.current(folder)
        if not source or issues:
            raise fs.KBError(f"{name}: release non valida ({'; '.join(issues) if issues else 'nessuna cartella'}).")
        print(f"ok: {name} {version} · {source}")
    if not operator:
        print("Cartella personale non controllata: aggiungi --operator <percorso>.")
        print("KB PASS")
        return
    personal = Path(operator).expanduser()
    print(f"ok: operatore {lib.operator_id(personal)} · {personal}")
    missing = []
    for name in sorted(bots):
        for stage in ("skills", "gestite"):
            folder = personal / "storico" / name / stage
            if folder.is_dir():
                print(f"ok: storico {name}/{stage}")
            else:
                missing.append(f"{name}/{stage}")
    for item in missing:
        # The plugin creates it at the first revision; a grant that forbids
        # writing there would only surface later, so name it now.
        print(f"avviso: storico {item} non presente (nasce alla prima revisione)")
    print(f"KB PASS{'' if not missing else ' con avvisi'}")


def scaffold(name, kb, root_level=False):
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
    print(f"{folder} pronta: condividila con l’utente (lettura e scrittura).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["templates", "verify", "scaffold"])
    parser.add_argument("name", nargs="?", help="operatore, per scaffold")
    parser.add_argument("--kb", type=Path, required=True,
                        help="KB come la vede questo utente (IT: il contenitore dei reparti)")
    parser.add_argument("--operator", default="", help="cartella personale da controllare (verify)")
    parser.add_argument("--root-level", action="store_true",
                        help="cartella personale alla radice della condivisione (scaffold)")
    args = parser.parse_args()
    try:
        if args.action == "templates":
            templates(args.kb)
        elif args.action == "scaffold":
            if not args.name:
                parser.error("scaffold richiede il nome dell’operatore")
            scaffold(args.name, args.kb, args.root_level)
        else:
            verify(args.kb, args.operator)
    except fs.KBError as exc:
        print(f"errore: {exc}")
        raise SystemExit(1) from None
