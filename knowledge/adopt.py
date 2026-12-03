"""Riconosce una cartella dai marcatori e ricostruisce la KB canonica.

Legge una radice locale (per esempio ``~/Nextcloud``), dice cosa contiene e propone come
portarla nel layout descritto in ``SPEC-ARCHITETTURA-CARTELLE.md``.

Non sposta mai i figli diretti della radice: quasi sempre sono condivisioni ricevute, e
spostarle dal filesystem le sposta per il proprietario (su Google Drive è lo stesso
oggetto) o non è proprio possibile (Drive condivisi). Per collocarle serve il meccanismo
del cloud, non lo script.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from . import files as fs
from .library import FAILURES, yaml_at

LIBRARY = "01-Biblioteca"
WORK = "10-Reparti"
PEOPLE = "20-Operatori"
NUMBERED = re.compile(r"^(\d{2})-(.+)$")
KINDS = ("sistema", "reparto", "reparto-legacy", "bot", "operatore", "conoscenza", "skill", "lavoro", "sconosciuto")


def kind(path: Path) -> tuple[str, str]:
    """The identity a folder declares with its own files, plus the evidence."""
    if not path.is_dir():
        return "sconosciuto", "non è una cartella"
    if fs.linked(path):
        return "sconosciuto", "collegamento simbolico"
    try:
        if (path / "operatore.yaml").is_file():
            yaml_at(path / "operatore.yaml")
            return "operatore", "operatore.yaml"
        if (path / "reparto.yaml").is_file():
            yaml_at(path / "reparto.yaml")
            return "reparto", "reparto.yaml"
        if (path / "_azienda_" / "reparto.yaml").is_file():
            yaml_at(path / "_azienda_" / "reparto.yaml")
            return "reparto-legacy", "_azienda_/reparto.yaml"
        if (path / "distribution.yaml").is_file() and (path / "SOUL.md").is_file():
            yaml_at(path / "distribution.yaml")
            return "bot", "distribution.yaml + SOUL.md"
        if (path / "AGENTS.md").is_file() and (path / "SETUP").is_dir():
            return "sistema", "AGENTS.md + SETUP/"
        if (path / "LEGGIMI.md").is_file():
            return "conoscenza", "LEGGIMI.md"
        if (path / "SKILL.md").is_file():
            return "skill", "SKILL.md"
    except FAILURES as exc:
        return "sconosciuto", f"marcatore illeggibile: {exc}"
    return "sconosciuto", "nessun marcatore"


def _contents(path: Path) -> list[Path]:
    """Everything a reparto owns, files included: `reparto.yaml` is a file."""
    try:
        return sorted(p for p in path.iterdir()
                      if not p.name.startswith(".") and p.name not in {".DS_Store", "Thumbs.db", "desktop.ini"})
    except OSError:
        return []


def _entries(path: Path) -> list[Path]:
    try:
        return sorted(p for p in path.iterdir() if p.is_dir())
    except OSError:
        return []


def scan(root: Path, kb: Path | None = None, depth: int = 2) -> list[dict]:
    """Classify every folder under *root*, descending into known structures only."""
    found: list[dict] = []

    def consider(path: Path, level: int) -> None:
        name, evidence = kind(path)
        found.append({"path": path, "kind": name, "why": evidence, "level": level})
        if level >= depth:
            return
        if kb is not None and path == Path(kb):
            # The KB root is the only folder classified *and* explored.
            for child in _entries(path):
                if not child.name.startswith(("_", ".")):
                    consider(child, level + 1)
        elif name == "reparto-legacy":
            for child in _entries(path / "_azienda_"):
                found.append({"path": child, "kind": kind(child)[0], "why": "dentro _azienda_", "level": level + 1})
        elif name in {"reparto", "operatore"}:
            inner = "bots" if name == "reparto" else "storico"
            for child in _entries(path / inner):
                found.append({"path": child, "kind": kind(child)[0], "why": f"dentro {inner}/", "level": level + 1})
        elif name == "sconosciuto":
            for child in _entries(path):
                if not child.name.startswith(("_", ".")):
                    consider(child, level + 1)

    for entry in _entries(root):
        if entry.name.startswith(("_", ".")):
            continue
        consider(entry, 0)
    return found


def _reparto_id(path: Path, name: str) -> str:
    marker = path / "reparto.yaml" if name == "reparto" else path / "_azienda_" / "reparto.yaml"
    return fs.slug(yaml_at(marker).get("reparto_id"))


def _number(paths: list[Path], ids: dict[Path, str], used: set[str] | None = None) -> dict[Path, str]:
    """Keep a folder's own number; otherwise take the first free one, alphabetically."""
    taken: dict[Path, str] = {}
    used = set() if used is None else used
    for path in sorted(paths, key=lambda p: ids[p]):
        match = NUMBERED.match(path.name)
        if match and match.group(1) not in used:
            taken[path] = match.group(1)
            used.add(match.group(1))
    free = [str(n).zfill(2) for n in range(1, 100) if str(n).zfill(2) not in used]
    for path in sorted(paths, key=lambda p: ids[p]):
        if path not in taken:
            taken[path] = free.pop(0)
            used.add(taken[path])
    return taken


def _title(path: Path, ident: str) -> str:
    """The human name of a reparto: its folder name without the number, else the id."""
    match = NUMBERED.match(path.name)
    name = (match.group(2) if match else path.name).strip()
    return name or ident.capitalize()


def _inside(path: Path, parent: Path) -> bool:
    return path != parent and path.is_relative_to(parent)


def plan(root: Path, kb: Path, depth: int = 2) -> dict:
    """What would change, without changing anything."""
    root, kb = Path(root).expanduser().resolve(), Path(kb).expanduser().resolve()
    if not root.is_dir():
        raise fs.KBError(f"Radice non disponibile: {root}.")
    findings = scan(root, kb, depth)
    repartos = {f["path"]: f for f in findings if f["kind"] in {"reparto", "reparto-legacy"}}
    operators = [f["path"] for f in findings if f["kind"] == "operatore"]
    ids = {path: _reparto_id(path, repartos[path]["kind"]) for path in repartos}
    inside = [path for path in repartos if _inside(path, kb)]
    used: set[str] = set()
    numbers = _number(sorted(inside, key=lambda p: ids[p]), ids, used)
    numbers.update(_number(sorted((p for p in repartos if p not in numbers), key=lambda p: ids[p]), ids, used))

    moves, creates, manual, warnings = [], [], [], []

    def move(source: Path, target: Path, what: str) -> None:
        entry = {"from": str(source.relative_to(root)), "to": str(target.relative_to(root)), "what": what}
        if not _inside(source, kb):
            # Never import from outside: on a mount that is a received share, and moving
            # it moves it for the owner. Placement belongs to the cloud.
            manual.append({**entry, "why": "fuori dalla KB: condivisione ricevuta, si colloca dal cloud"})
        elif target.exists():
            warnings.append({"path": entry["to"], "why": "la destinazione esiste già: nessuna mossa"})
        elif not _inside(target, kb):
            warnings.append({"path": entry["to"], "why": "destinazione fuori dalla KB"})
        else:
            moves.append(entry)

    for path, finding in repartos.items():
        label = f"{numbers[path]}-{_title(path, ids[path])}"
        library, work = kb / LIBRARY / label, kb / WORK / label
        if path.name == label and path.parent == kb / LIBRARY:
            continue  # già a posto
        if not _inside(path, kb):
            manual.append({"from": str(path.relative_to(root)), "to": str(library.relative_to(root)),
                           "why": "fuori dalla KB: condivisione ricevuta, si colloca dal cloud"})
            continue
        area = path / "_azienda_" if finding["kind"] == "reparto-legacy" else path
        creates.append(library)
        creates.append(work)
        for child in _contents(area):
            move(child, library / child.name, "reparto")
        for child in _contents(path):
            # Whatever else the reparto keeps is theirs: it moves as it is, never read.
            if child.name == "_azienda_" or child.name.startswith("_"):
                continue
            move(child, work / child.name, "contenuto del reparto")

    for path in operators:
        label = path.name
        target = kb / PEOPLE / label
        if _inside(path, kb / PEOPLE):
            continue
        creates.append(target.parent)
        move(path, target, "cartella operatore")

    for finding in findings:
        if finding["kind"] == "bot" and not any(_inside(finding["path"], p) for p in repartos):
            warnings.append({"path": str(finding["path"].relative_to(root)), "why": "bot fuori da un reparto"})
        if finding["kind"] == "skill" and not any(_inside(finding["path"], p) for p in repartos):
            warnings.append({"path": str(finding["path"].relative_to(root)), "why": "skill sciolta, non un bot"})

    return {"root": str(root), "kb": str(kb), "moves": moves, "creates": sorted({str(c.relative_to(root)) for c in creates}),
            "manual": manual, "warnings": warnings}


def apply(result: dict) -> dict:
    """Create the folders and move what the plan marked as safe."""
    root = Path(result["root"])
    done, skipped = [], []
    for relative in result["creates"]:
        (root / relative).mkdir(parents=True, exist_ok=True)
        done.append({"created": relative})
    for entry in result["moves"]:
        source, target = root / entry["from"], root / entry["to"]
        if target.exists() or not source.exists():
            skipped.append({**entry, "why": "sorgente o destinazione non disponibile"})
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        done.append({"moved": entry["from"], "to": entry["to"]})
        _prune(source.parent, Path(result["kb"]))
    return {"done": done, "skipped": skipped}


KEPT = {LIBRARY, WORK, PEOPLE, "Operatori"}


def _prune(folder: Path, kb: Path) -> None:
    """Remove the shells a move leaves behind, never a shared container."""
    while _inside(folder, kb) and folder.name not in KEPT:
        try:
            if any(folder.iterdir()):
                return
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


def verify(kb: Path) -> dict:
    """The canonical layout, checked with the same rules the plugin uses."""
    from . import library

    kb = Path(kb).expanduser()
    problems: list[str] = []
    if not (kb / LIBRARY).is_dir():
        problems.append(f"manca {LIBRARY}/")
    try:
        areas = library.departments([str(kb / LIBRARY)])
    except FAILURES as exc:
        return {"ok": False, "problems": [str(exc)]}
    if not areas:
        problems.append(f"nessun reparto in {LIBRARY}/")
    for ident, area in sorted(areas.items()):
        try:
            for bot, folder in library.bot_folders({"roots": [str(area.parent)]}).items():
                source, _version, _, issues = library.current(folder)
                if not source or issues:
                    problems.append(f"{ident}/{bot}: {issues or 'release non valida'}")
        except FAILURES as exc:
            problems.append(f"{ident}: {exc}")
    for folder in sorted((kb / PEOPLE).glob("*")) if (kb / PEOPLE).is_dir() else []:
        if folder.is_dir() and not (folder / "operatore.yaml").is_file():
            problems.append(f"{PEOPLE}/{folder.name}: manca operatore.yaml")
    for stray in sorted(kb.glob("*/_azienda_")):
        if (stray / "reparto.yaml").is_file():
            problems.append(f"layout attuale non migrato: {stray.relative_to(kb)}")
    return {"ok": not problems, "problems": problems, "reparti": sorted(areas)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ricostruisce la KB canonica da una cartella radice.")
    parser.add_argument("--root", type=Path, default=Path.home() / "Nextcloud", help="radice locale da leggere")
    parser.add_argument("--kb", type=Path, help="cartella KB da costruire (default: <root>/KB)")
    parser.add_argument("--depth", type=int, default=2, help="livelli da esplorare sotto la radice")
    parser.add_argument("--apply", action="store_true", help="esegue il piano")
    parser.add_argument("--verify", action="store_true", help="controlla una KB già costruita")
    args = parser.parse_args(argv)
    kb = args.kb or args.root / "KB"
    try:
        if args.verify:
            outcome = verify(kb)
            print(json.dumps(outcome, indent=2, ensure_ascii=False))
            return 0 if outcome["ok"] else 1
        result = plan(args.root, kb, args.depth)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if args.apply:
            print(json.dumps(apply(result), indent=2, ensure_ascii=False))
    except FAILURES as exc:
        print(f"errore: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
