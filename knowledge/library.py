"""Discover releases from actual shares; let Hermes install and update profiles."""

import contextlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from tempfile import NamedTemporaryFile

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from . import files as fs
from . import hybrid

ID = "hermes-kb"
FAILURES = (OSError, ValueError, UnicodeError)
KB_CLI_HINT = (
    "KB: usa --kb <cartella dell’operatore>: "
    "la cartella offline dell’operatore contiene biblioteche, profilo e deposito."
)


def yaml_at(path):
    try:
        data = YAML(typ="safe").load(fs.read_text(path))  # windows-footgun: ok -- files.read_text() reads utf-8-sig
    except OSError as exc:
        raise fs.KBError(
            f"File non disponibile: {path}. Rendilo offline nel client cloud."
        ) from exc
    except (ValueError, YAMLError) as exc:
        raise fs.KBError(f"YAML non valido: {path}.") from exc
    if not isinstance(data, dict):
        raise fs.KBError(f"YAML non valido: {path}.")
    return data


def root():
    try:
        from hermes_constants import get_default_hermes_root, get_hermes_home

        return get_default_hermes_root(home=get_hermes_home()).resolve()
    except ImportError:
        home = os.environ.get("HERMES_HOME", "").strip()
        return (Path(home).expanduser() if home else Path.home() / ".hermes").resolve()


def data_dir():
    return root() / "plugin-data" / ID


def roots(paths):
    if (
        not isinstance(paths, list)
        or not paths
        or any(not isinstance(p, str) or not p.strip() for p in paths)
    ):
        raise fs.KBError("Indica almeno una condivisione di reparto.")
    return list(dict.fromkeys(str(resolve_folder(p)) for p in paths))


def resolve_folder(raw):
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise fs.KBError(f"Indica un percorso assoluto: {raw}.")
    try:
        path = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise fs.KBError(
            f"Cartella non disponibile: {raw}. Rendila disponibile offline e riprova."
        ) from exc
    if not path.is_dir():
        raise fs.KBError(f"Cartella non valida: {raw}.")
    home = root()
    if path.is_relative_to(home) or home.is_relative_to(path):
        raise fs.KBError("La KB deve essere esterna alla cartella di ReQurv One.")
    return path


def discover_kb(path):
    """Recognize a flat received share, an operator folder or an organized IT tree by its markers."""
    base = resolve_folder(path)
    personal = []
    if fs.child(base, "operatore.yaml").exists():
        personal.append(base)
    containers = []
    sources = []
    for folder in fs.directories(base):
        if departments([str(folder)]):
            sources.append(folder)
        elif fs.child(folder, "operatore.yaml").exists():
            personal.append(folder)
        elif any(
            fs.child(entry, "operatore.yaml").exists()
            for entry in fs.directories(folder)
        ):
            containers.append(folder)
    if len(personal) + len(containers) != 1:
        raise fs.KBError(
            "La KB deve contenere una cartella personale con operatore.yaml per l’operatore "
            "(anche direttamente nella radice), oppure un solo contenitore di operatori per l’IT."
        )
    if containers:
        operators = containers[0]
        entries = [
            entry
            for entry in fs.directories(operators)
            if fs.child(entry, "operatore.yaml").exists()
        ]
        if len({operator_id(entry) for entry in entries}) != len(entries):
            raise fs.KBError(
                "Il contenitore IT dichiara lo stesso operatore in più cartelle."
            )
    return (
        base,
        [str(folder) for folder in sources],
        str(personal[0]) if personal else "",
        str(containers[0]) if containers else "",
    )


def kb2_delivery(folder):
    """A received KB profile declares its assigned bots in operatore.yaml."""
    marker = fs.child(folder, "operatore.yaml")
    if not marker.is_file():
        return False
    try:
        data = yaml_at(marker)
    except fs.KBError:
        return False  # another check reports the malformed marker
    bots = data.get("bots")
    return isinstance(bots, dict) and bool(bots)


def kb2_markers(folder):
    """Explicit KB markers: root marker, sealed library skills, assigned profile.

    A classic operator carries ``operatore_id``+``revisione`` and a classic bot
    package keeps ``release.json`` inside the bot folder: neither is a KB marker,
    and a plain ``skills`` folder without its seal is not one either, so directory
    contents never decide the format.
    """
    return (
        fs.child(folder, "kb2.yaml").is_file()
        or fs.child(folder, "skills", "release.json").is_file()
        or kb2_delivery(folder)
    )


def kb2_format(base):
    """Recognize KB only by explicit markers in the selected root or its folders."""
    base = Path(base)
    return kb2_markers(base) or any(kb2_markers(folder) for folder in fs.directories(base))


def kb2_it_tree(base):
    """Recognize the IT view: root marker or the two IT containers with profiles."""
    base = Path(base)
    try:
        marker = fs.child(base, "kb2.yaml")
        if marker.is_file() and yaml_at(marker).get("vista") == "IT":
            return True
        profiles = fs.child(base, "20-Profili")
        deposits = fs.child(base, "30-Depositi")
        if not (profiles.is_dir() and deposits.is_dir()):
            return False
        return any(
            fs.child(entry, "operatore.yaml").is_file()
            for entry in fs.directories(profiles)
        )
    except FAILURES:
        return False


def inspect_selective(base, *, check_previous=True):
    """An operator groups the independently shared KB folders locally, in any order."""
    sources, deliveries, deposits = [], [], []
    for folder in fs.directories(base):
        if fs.child(folder, "reparto.yaml").is_file():
            sources.append(str(folder))
        marker = fs.child(folder, "operatore.yaml")
        if marker.is_file():
            data = yaml_at(marker)
            # Inside KB only: the received profile carries the assignment.
            if "bots" in data or fs.child(folder, "release.json").is_file():
                deliveries.append(folder)
            else:
                deposits.append(folder)
    if not sources or len(deliveries) != 1 or len(deposits) != 1:
        raise fs.KBError(
            "KB: seleziona la cartella offline di un solo operatore con le biblioteche, "
            "il profilo e il deposito. Non selezionare l’archivio IT."
        )
    cfg = {"roots": roots(sources), "assignment": str(deliveries[0]), "personal": str(deposits[0])}
    if _is_it_view_path(base):
        cfg["it_view"] = True
    # Read-only pre-check: validate and connect must reject the same format/account changes.
    if check_previous:
        check_format({**cfg, "operator": operator_id(deliveries[0])})
    plan = hybrid.plan(cfg["roots"], cfg["assignment"], cfg["personal"])
    if check_previous:
        for bot in plan["bots"]:
            check_profile(bot, managed(bot))
    if check_previous:
        marker = data_dir() / "assegnazione.json"
        hybrid.check_revision(fs.read(marker) if marker.exists() else {}, plan)
    depts = sorted({key for spec in plan["bots"].values() for key in spec["knowledge"] if key != "sistema"})
    cfg.update(kb=str(base), operator=plan["operator"], departments=depts, bots=sorted(plan["bots"]))
    return {"connection": cfg, "departments": depts, "bots": cfg["bots"], "valid": True,
            "errors": [], "warnings": [], "switches_account": False}


def inspect_it_tree(base):
    """Describe the IT tree and list the operator profiles available for impersonation."""
    base = Path(base)
    profiles = fs.child(base, "20-Profili")
    deposits = fs.child(base, "30-Depositi")
    if not profiles.is_dir() or not deposits.is_dir():
        raise fs.KBError("Vista IT KB incompleta: mancano 20-Profili o 30-Depositi.")
    deposit_ids = set()
    for folder in fs.directories(deposits):
        marker = fs.child(folder, "operatore.yaml")
        if not marker.is_file():
            continue
        try:
            deposit_ids.add(operator_id(folder))
        except FAILURES:
            continue
    operators, seen, warnings = [], set(), []
    for folder in fs.directories(profiles):
        marker = fs.child(folder, "operatore.yaml")
        if not marker.is_file():
            continue
        try:
            doc = yaml_at(marker)
            person = fs.slug(doc.get("operatore_id"))
        except FAILURES as exc:
            warnings.append(str(exc))
            continue
        if person in seen:
            warnings.append(f"Profilo duplicato per {person}.")
            continue
        seen.add(person)
        bots = doc.get("bots") if isinstance(doc.get("bots"), dict) else {}
        departments = sorted({
            fs.slug(spec.get("reparto"))
            for spec in bots.values()
            if isinstance(spec, dict) and spec.get("reparto")
        })
        has_deposit = person in deposit_ids
        if not has_deposit:
            warnings.append(f"Deposito mancante per {person}.")
        operators.append({
            "id": person,
            "bots": sorted(str(bot) for bot in bots),
            "departments": departments,
            "deposit": has_deposit,
        })
    if not operators:
        raise fs.KBError("Nessun profilo utente trovato nella vista IT.")
    return {
        "valid": True,
        "mode": "it",
        "connection": {},
        "departments": sorted({dept for row in operators for dept in row["departments"]}),
        "bots": sorted({bot for row in operators for bot in row["bots"]}),
        "operators": operators,
        "errors": [],
        "warnings": warnings,
        "switches_account": False,
    }


def _it_operator_paths(base, operator):
    person = fs.slug(operator)
    profiles = []
    for folder in fs.directories(fs.child(base, "20-Profili")):
        marker = fs.child(folder, "operatore.yaml")
        if marker.is_file():
            try:
                if operator_id(folder) == person:
                    profiles.append(folder)
            except FAILURES:
                continue
    deposits = []
    for folder in fs.directories(fs.child(base, "30-Depositi")):
        marker = fs.child(folder, "operatore.yaml")
        if marker.is_file():
            try:
                if operator_id(folder) == person:
                    deposits.append(folder)
            except FAILURES:
                continue
    if len(profiles) != 1:
        raise fs.KBError(f"Profilo utente non trovato o ambiguo: {person}.")
    if len(deposits) != 1:
        raise fs.KBError(f"Deposito personale non trovato o ambiguo: {person}.")
    return profiles[0], deposits[0]


def _it_library_map(base):
    libraries = {}
    for folder in fs.directories(fs.child(base, "01-Biblioteca")):
        marker = fs.child(folder, "reparto.yaml")
        if not marker.is_file():
            continue
        ident = fs.slug(yaml_at(marker).get("reparto_id"))
        if ident in libraries:
            raise fs.KBError(f"Due biblioteche dichiarano lo stesso reparto: {ident}.")
        libraries[ident] = folder
    return libraries


def materialize_it_view(base, operator):
    """Build the local operator view from the IT tree; never write to the cloud tree."""
    base = Path(base)
    profile, deposit = _it_operator_paths(base, operator)
    doc = yaml_at(fs.child(profile, "operatore.yaml"))
    bots = doc.get("bots")
    if (
        doc.get("schema") != 1
        or type(doc.get("revisione")) is not int
        or doc["revisione"] < 1
        or not isinstance(bots, dict)
        or not bots
    ):
        raise fs.KBError("Manifesto operatore incompleto.")
    libraries = _it_library_map(base)
    needed = {"sistema"}
    for bot, spec in bots.items():
        if not isinstance(spec, dict) or not spec.get("reparto"):
            raise fs.KBError(f"Configurazione bot non valida: {bot}.")
        needed.add(fs.slug(spec.get("reparto")))
    missing = sorted(needed - set(libraries))
    if missing:
        raise fs.KBError(f"Biblioteca non disponibile: {', '.join(missing)}.")
    # A private directory per apply: unpredictable name, mode 0700, never reused. A shared
    # /tmp/<fixed name> is readable by other local users and can be pre-planted as a symlink.
    target = Path(tempfile.mkdtemp(prefix=f"requrv-one-kb-views-{fs.slug(operator)}-"))
    ignore = shutil.ignore_patterns(".DS_Store", "._*", "Thumbs.db")
    try:
        (target / ".requrv-it-view").write_text("requrv-one-it-view\n", encoding="utf-8")
        for ident in sorted(needed):
            folder = libraries[ident]
            _copy_tree(folder, target / folder.name, ignore)
        _copy_tree(profile, target / profile.name, ignore)
        _copy_tree(deposit, target / deposit.name, ignore)
        report = inspect_selective(target, check_previous=False)
        return target, report
    except FAILURES:
        shutil.rmtree(target, ignore_errors=True)
        raise


def _copy_tree(source, dest, ignore):
    """Copy a tree of the IT share without ever dereferencing a link.

    shutil.copytree defaults to following symlinks: a link in the shared tree would pull a
    local file into the operator view. Links are copied as links here and fs.inventory then
    rejects them before anything is used.
    """
    shutil.copytree(source, dest, ignore=ignore, symlinks=True)
    fs.inventory(dest)


def _remove_local_profile(target):
    """Delete one local profile through the CLI so a live gateway releases its stores first.

    Removing a served profile's directory under the gateway replaces its ``state.db`` from under
    the writer and turns every later session write into ``storage_unavailable``. ``profile delete``
    stops the profile's backend and notifies the multiplexer before it removes the tree.

    Returns False when the profile still exists on disk; the caller must then keep its
    ``profile.json`` marker so the next check reports the conflict instead of silently
    forgetting that this host once managed it.
    """
    if not target.is_dir() or fs.linked(target.parent) or fs.linked(target):
        return True
    try:
        run("profile", "delete", target.name, "--yes")
    except FAILURES:
        return False
    return True


def _is_it_view_path(path):
    """Whether *path* is one of the private temporary copies made by ``apply_it_operator``."""
    if not path or not isinstance(path, (str, os.PathLike)):
        return False
    try:
        view = Path(path).resolve(strict=True)
        temp = Path(tempfile.gettempdir()).resolve()
    except (OSError, TypeError, ValueError):
        return False
    if view.parent != temp or not view.name.startswith("requrv-one-kb-views-"):
        return False
    marker = view / ".requrv-it-view"
    return marker.is_file() and not marker.is_symlink()


def _remove_it_view(view):
    if view is not None and _is_it_view_path(view):
        shutil.rmtree(view, ignore_errors=True)


def _read_connection():
    path = data_dir() / "connection.json"
    cfg = fs.read(path) if path.exists() else {}
    if cfg and cfg.get("kb") and _is_it_view_path(cfg["kb"]):
        cfg["it_view"] = True
    return cfg


def connection():
    return _read_connection()


def _reset_local_operator_state_locked(*, keep_connection=False):
    data = data_dir()
    if not data.exists():
        return
    bots = data / "bots"
    if bots.is_dir():
        for folder in sorted(bots.iterdir()):
            if not folder.is_dir() or fs.linked(folder):
                continue
            if (folder / "profile.json").is_file() and not _remove_local_profile(root() / "profiles" / fs.slug(folder.name)):
                # Keep both the marker and the local store: deleting the marker would make
                # the surviving profile look unmanaged and block re-enrolling the same bot.
                continue
            shutil.rmtree(folder)
        with contextlib.suppress(OSError):
            bots.rmdir()
    for name in ("connection.json", "last.json", "assegnazione.json"):
        if keep_connection and name == "connection.json":
            continue
        path = data / name
        if path.exists() or path.is_symlink():
            path.unlink()


def reset_local_operator_state():
    """Clear the local KB state before impersonating another person.

    Only the bot profiles this plugin provisioned (the ones recorded under
    ``plugin-data/hermes-kb/bots/<bot>/profile.json``) are removed: a profile the user
    created outside the KB is never touched. Local KB state (bot stores, connection) is
    cleared too, together with the previous temporary IT view.
    """
    old_view = None
    with fs.lock(data_dir() / "check.lock"):
        previous = connection()
        old_view = previous.get("kb") if previous.get("it_view") else None
        _reset_local_operator_state_locked()
    _remove_it_view(old_view)


def apply_it_operator(base, operator):
    """Validate and activate an operator view from the IT tree after a local reset."""
    base = resolve_folder(base)
    if not kb2_it_tree(base):
        raise fs.KBError("La cartella selezionata non è una vista IT KB.")
    view, report = materialize_it_view(base, operator)
    report["connection"]["it_view"] = True
    data = data_dir()
    committed = False
    try:
        # Same lock as reconcile: the view cannot be replaced while a check is reading it.
        with fs.lock(data / "check.lock"):
            previous = connection()
            old_view = previous.get("kb") if previous.get("it_view") else None
            if previous and not previous.get("it_view"):
                raise fs.KBError(
                    "Usa un’installazione ReQurv One separata: la connessione attuale non è una vista IT."
                )
            check_format(report["connection"], allow_view_switch=True)
            persist_connection(report, allow_view_switch=True)
            committed = True
            _reset_local_operator_state_locked(keep_connection=True)
        _remove_it_view(old_view)
    except BaseException:
        if not committed:
            _remove_it_view(view)
        raise
    return {**state(), "report": report}


def check_format(cfg, *, allow_view_switch=False):
    """Refuse a different KB format or account before anything is written."""
    previous = connection()
    old_selective = bool(previous.get("assignment"))
    selective = bool(cfg.get("assignment"))
    if previous and old_selective != selective:
        current = "KB" if old_selective else "classica"
        raise fs.KBError(
            "Usa un’installazione ReQurv One separata per cambiare formato KB: "
            f"la connessione attuale è {current}."
        )
    if selective:
        if (
            previous
            and previous.get("operator") != cfg.get("operator")
            and not (allow_view_switch and previous.get("it_view"))
        ):
            raise fs.KBError(
                "Usa un’installazione ReQurv One separata per cambiare utenza: "
                "i bot KB sono associati a un altro operatore."
            )
        if not previous and not allow_view_switch and any(data_dir().glob("bots/*/profile.json")):
            raise fs.KBError("Sono presenti bot già gestiti: usa un’installazione separata per questa KB.")
    check_account(cfg, allow_view_switch=allow_view_switch)


def inspect_kb(path):
    base = resolve_folder(path)
    if kb2_it_tree(base):
        return inspect_it_tree(base)
    if kb2_format(base):
        return inspect_selective(base)
    base, sources, personal, operators = discover_kb(str(base))
    previous = connection()
    cfg = {"roots": roots(sources)}
    if personal:
        cfg["personal"] = str(resolve_folder(personal))
        cfg["operator"] = operator_id(Path(cfg["personal"]))
    if operators:
        cfg["operators"] = str(resolve_folder(operators))
    areas = departments(cfg["roots"])
    report = inspect_releases(cfg, areas)
    report["connection"].update(
        kb=str(base), departments=report["departments"], bots=report["bots"]
    )
    report["switches_account"] = not (
        previous is not None
        and (previous.get("operator"), bool(previous.get("operators")))
        == (cfg.get("operator"), bool(cfg.get("operators")))
    )
    return report


def operator_roots(path):
    """The operator's own share is the KB root when it carries operatore.yaml."""
    return (
        [str(resolve_folder(path))]
        if fs.child(resolve_folder(path), "operatore.yaml").exists()
        else []
    )


def inspect_operator_share(path):
    """An operator's received tree holds its personal folder beside the departments it sees."""
    base = resolve_folder(path)
    roots = operator_roots(base)
    if not roots:
        raise fs.KBError("La cartella personale deve contenere operatore.yaml.")
    sources = []
    for folder in fs.directories(base):
        if departments([str(folder)]):
            sources.append(str(folder))
    if not sources:
        raise fs.KBError("La KB dell’operatore non contiene nessun reparto.")
    return inspect_connection(sources, personal=str(base))


def departments(paths):
    """Reparti sotto queste radici, nel layout attuale o in quello canonico.

    Attuale: ``<radice>/<Reparto>/_azienda_/reparto.yaml``. Canonico:
    ``<radice>/<Reparto>/reparto.yaml``. In entrambi il marcatore decide, mai il nome.
    """
    result = {}
    for path in map(Path, paths):
        if not path.is_dir():
            raise fs.KBError(f"Condivisione non disponibile: {path}.")
        candidates = [path, *fs.directories(path)]
        for folder in candidates:
            try:
                area = fs.child(folder, "_azienda_")
                marker = fs.child(area, "reparto.yaml")
                if not marker.is_file():
                    area, marker = folder, fs.child(folder, "reparto.yaml")
            except OSError:
                continue  # an unreadable placeholder is not a department

            if not marker.is_file():
                continue
            ident = fs.slug(yaml_at(marker).get("reparto_id"))
            if ident in result and result[ident] != area:
                raise fs.KBError(
                    f"Due condivisioni dichiarano lo stesso reparto: {ident}."
                )
            result[ident] = area
    return result


def bot_folders(cfg, *, areas=None):
    result = {}
    if areas is None:
        areas = departments(cfg.get("roots", []))
    for area in areas.values():
        for folder in fs.directories(fs.child(area, "bots")):
            ident = fs.slug(folder.name)
            if ident in {"hermes", "test", "tmp", "root", "sudo"}:
                raise fs.KBError(f"Nome bot riservato da Hermes: {ident}.")
            if ident in result:
                raise fs.KBError(f"Due fonti dichiarano lo stesso bot: {ident}.")
            result[ident] = folder
    return result


def inspect_connection(paths, personal="", archive="", operators=""):
    """Use exactly the same read-only checks for preview and save."""
    cfg = {"roots": roots(paths)}
    if any(kb2_format(Path(path)) for path in cfg["roots"]):
        raise fs.KBError(KB_CLI_HINT)
    areas = departments(cfg["roots"])
    if not areas:
        raise fs.KBError(
            "Nessun reparto trovato: scegli le cartelle con _azienda_/reparto.yaml."
        )
    if bool(personal) == bool(operators):
        raise fs.KBError(
            "Indica la cartella personale oppure il contenitore Operatori per l’IT."
        )
    for key, raw in (
        ("personal", personal),
        ("archive", archive),
        ("operators", operators),
    ):
        if raw:
            cfg[key] = str(resolve_folder(raw))
    if personal:
        cfg["operator"] = operator_id(Path(cfg["personal"]))
        if archive and operator_id(Path(cfg["archive"])) != cfg["operator"]:
            raise fs.KBError("Deposito e archivio appartengono a operatori diversi.")
    if archive and not personal:
        raise fs.KBError("L’archivio separato è un’impostazione operatore.")
    if operators and any(
        Path(p).is_relative_to(Path(cfg["operators"])) for p in cfg["roots"]
    ):
        raise fs.KBError("Il contenitore Operatori non è una condivisione di reparto.")
    return inspect_releases(cfg, areas)


def require_classic(cfg, areas):
    """A classic selection must never read a KB root, even through explicit --root paths."""
    candidates = [*map(Path, cfg.get("roots", [])), *map(Path, areas.values())]
    if cfg.get("personal"):
        candidates.append(Path(cfg["personal"]))
    if any(kb2_format(path) for path in candidates):
        raise fs.KBError(KB_CLI_HINT)


def inspect_releases(cfg, areas):
    require_classic(cfg, areas)
    check_format(cfg)
    bots = bot_folders(cfg, areas=areas)
    errors = [] if bots else ["Nessun bot pubblicato nelle condivisioni selezionate."]
    warnings = []
    for bot, folder in sorted(bots.items()):
        _, _, _, issues = current(folder)
        try:
            check_profile(bot, managed(bot))
        except FAILURES as exc:
            issues.append(str(exc))
        errors.extend(f"{bot}: {issue}" for issue in issues)
        if cfg.get("personal"):
            history = fs.child(Path(cfg["personal"]), "storico", bot)
            if not history.is_dir():
                warnings.append(
                    f"Storico non ancora presente per {bot}: verrà creato al primo salvataggio."
                )
    return {
        "connection": cfg,
        "departments": sorted(areas),
        "bots": sorted(bots),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }


def check_account(cfg, *, allow_view_switch=False):
    previous = connection()
    old_identity = (previous.get("operator"), bool(previous.get("operators")))
    new_identity = (cfg.get("operator"), bool(cfg.get("operators")))
    if (
        previous
        and old_identity != new_identity
        and not (allow_view_switch and previous.get("it_view"))
        and any(data_dir().glob("bots/*/profile.json"))
    ):
        raise fs.KBError(
            "Usa un’installazione ReQurv One separata per cambiare utenza: ci sono bot già associati."
        )


def connect(paths, personal="", archive="", operators=""):
    return save_connection(inspect_connection(paths, personal, archive, operators))


def connect_kb(path):
    base = resolve_folder(path)
    if kb2_it_tree(base):
        raise fs.KBError("Vista IT: seleziona un utente e premi Applica.")
    return save_connection(inspect_kb(path))


def connect_operator_share(path):
    return save_connection(inspect_operator_share(path))


def save_connection(report):
    if not report["valid"]:
        raise fs.KBError("\n".join(report["errors"]))
    with fs.lock(data_dir() / "check.lock"):
        persist_connection(report)
        _enable_auto_updates_best_effort(config_path())
    return {**state(), "report": report}


def persist_connection(report, *, allow_view_switch=False):
    if not report["valid"]:
        raise fs.KBError("\n".join(report["errors"]))
    cfg = report["connection"]
    check_format(cfg, allow_view_switch=allow_view_switch)
    if cfg != connection():
        (data_dir() / "last.json").unlink(missing_ok=True)
        fs.save(data_dir() / "connection.json", cfg)
    return cfg


def operator_id(folder):
    return fs.slug(yaml_at(fs.child(folder, "operatore.yaml")).get("operatore_id"))


def skill_info(folder):
    path = fs.child(folder, "SKILL.md")
    content = fs.read_text(path)  # windows-footgun: ok -- files.read_text() reads utf-8-sig
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---" or len(lines) > 500:
        raise fs.KBError(
            f"SKILL.md non valido (frontmatter, massimo 500 righe): {folder.name}."
        )
    try:
        end = lines.index("---", 1)
        meta = YAML(typ="safe").load("\n".join(lines[1:end]))
    except (ValueError, YAMLError) as exc:
        raise fs.KBError(f"Frontmatter non valido: {folder.name}.") from exc
    name = meta.get("name") if isinstance(meta, dict) else None
    if fs.slug(name) != folder.name or "--" in name or name.endswith("-"):
        raise fs.KBError(f"Nome della skill non valido: {folder.name}.")
    description = meta.get("description")
    if (
        not isinstance(description, str)
        or not description.strip()
        or len(description) > 1024
    ):
        raise fs.KBError(f"Descrizione non valida: {folder.name}.")
    return meta


def skill_files(folder):
    skill_info(folder)
    paths = fs.inventory(folder)
    for name in paths:
        pieces = name.split("/")
        if any(part.startswith(".") for part in pieces) or (
            name != "SKILL.md"
            and (
                len(pieces) < 2 or pieces[0] not in {"scripts", "references", "assets"}
            )
        ):
            raise fs.KBError(f"File fuori dal formato Agent Skills: {name}.")
    return paths


def release(root, bot):
    manifest = yaml_at(fs.child(root, "distribution.yaml"))
    ver = fs.version(str(manifest.get("version")))
    if manifest.get("name") != bot:
        raise fs.KBError(f"Identità incoerente: {root}.")
    if set(manifest) - {"name", "version", "description", "author", "requires_hermes"}:
        raise fs.KBError(f"Manifest della distribuzione non supportato: {root}.")
    sealed = fs.verified(root, "release.json")
    if sealed.get("version") != manifest["version"]:
        raise fs.KBError(f"Versione del sigillo diversa da distribution.yaml: {root}.")
    contents = sealed["files"]
    for name in contents:
        parts = name.split("/")
        if name not in {"distribution.yaml", "SOUL.md"} and (
            len(parts) < 3 or parts[0] != "skills"
        ):
            raise fs.KBError(f"File non ammesso nel pacchetto: {name}.")
    for skill in fs.directories(fs.child(root, "skills")):
        skill_files(skill)
    if "SOUL.md" not in contents:
        raise fs.KBError(f"Identità del bot mancante: {root}.")
    return ver, contents


def seal(bot, paths=None):
    """Seal from an explicit share before the KB has been connected."""
    cfg = {"roots": roots(paths)} if paths else connection()
    folder = bot_folders(cfg).get(fs.slug(bot))
    if not folder:
        raise fs.KBError(f"Bot {bot} non trovato nelle condivisioni collegate.")
    manifest = fs.child(folder, "release.json")
    before = fs.read(manifest) if manifest.is_file() else {}
    declared = ".".join(
        map(
            str,
            fs.version(str(yaml_at(fs.child(folder, "distribution.yaml"))["version"])),
        )
    )
    contents = fs.inventory(folder, ("release.json",))
    if before.get("files") == contents and before.get("version") == declared:
        raise fs.KBError(
            f"{bot} {declared} è già sigillato con questi contenuti: cambia la versione per pubblicare."
        )
    fs.save(manifest, {"version": declared, "files": contents})
    try:
        ver, checked = release(folder, bot)
    except FAILURES:
        if before:
            fs.save(manifest, before)
        else:
            manifest.unlink(missing_ok=True)
        raise
    return {"bot": bot, "version": ".".join(map(str, ver)), "files": len(checked)}


def current(folder):
    """The bot folder is the only published version: validate it in place."""
    try:
        ver, contents = release(folder, folder.name)
        return folder, ".".join(map(str, ver)), contents, []
    except FAILURES as exc:
        return None, "", {}, [str(exc)]


def store(bot):
    return data_dir() / "bots" / fs.slug(bot)


def official(bot, state):
    if state.get("view"):
        return fs.child(store(bot), "views", state["view"])
    return store(bot) / "cache" / state["version"] / "skills"


def managed(bot):
    path = store(bot) / "profile.json"
    return fs.read(path) if path.is_file() else {}


def profile(bot):
    return root() / "profiles" / fs.slug(bot)


def run(*args, selected=None):
    from hermes_cli.chat_launch import hermes_command
    from hermes_cli.profile_env import global_env_snapshot

    env = global_env_snapshot(root())
    # CLI provisioning needs OS/runtime paths, never the gateway launch profile's credentials.
    for key in (
        "HERMES_DISTRIBUTION",
        "HERMES_DISABLE_LAZY_INSTALLS",
        "SystemRoot",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "TEMP",
        "TMP",
        "COMSPEC",
        "PATHEXT",
    ):
        if (
            key in os.environ
        ):  # health: allow HX002 -- process identity and OS paths, not profile settings
            env[key] = os.environ[key]
    env.pop("HERMES_PROFILE", None)
    env.pop("HERMES_CONFIG_PATH", None)
    argv = ["-p", selected, *args] if selected else list(args)
    try:
        p = subprocess.run(
            hermes_command(argv),
            env=env,
            text=True,
            capture_output=True,
            timeout=160,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise fs.KBError(f"Hermes non ha terminato: {' '.join(argv[:4])}.") from exc
    if p.returncode:
        raise fs.KBError(f"Hermes: {(p.stderr.strip() or p.stdout.strip())[-1200:]}")
    return p.stdout


def discard_masked(bot, previous):
    """Drop prepared copies identical to the outgoing official.

    With skills.write_approval a preparation can be abandoned unedited: the copy
    in `active` would then win over the new certified version on every later
    release, and only a successful check could ever reveal it. Comparing with the
    official being replaced is the only point where this cannot be missed.
    """
    if not previous:
        return
    for folder in fs.directories(store(bot) / "active"):
        source = fs.child(official(bot, previous), folder.name)
        if not source.is_dir():
            continue
        try:
            same = fs.inventory(folder) == fs.inventory(source)
        except FAILURES:
            continue
        if same:
            shutil.rmtree(folder)
            (store(bot) / "prepared" / f"{folder.name}.json").unlink(missing_ok=True)


def turn_block(bot):
    """The reason a turn cannot start on this bot, or '' when it can.

    An unfinished alignment is the only blocking state: a bot busy with another
    turn is not, or a second chat or a delegated child would inherit an error
    message that has nothing to do with what is happening.
    """
    pending = store(bot) / "install.json"
    if not pending.is_file():
        return ""
    try:
        reason = fs.read(pending).get("error", "")
    except FAILURES:
        reason = ""
    cause = f" Causa: {reason}." if isinstance(reason, str) and reason.strip() else ""
    return f"Allineamento del bot non completato.{cause} Riprova dopo «Allinea bot»."


def check_profile(bot, st):
    """Refuse to touch a profile we did not install; our own unfinished install may continue."""
    home = profile(bot)
    if fs.linked(home.parent) or fs.linked(home):
        raise fs.KBError("Il profilo omonimo è un collegamento; non è stato toccato.")
    try:
        from hermes_cli.profiles_run_elsewhere import run_elsewhere
    except ImportError:
        run_elsewhere = None
    if run_elsewhere is not None and run_elsewhere(bot, root=root()) is not None:
        raise fs.KBError(
            "Il profilo omonimo è gestito da un altro gateway; non è stato toccato."
        )
    if not home.exists() or st or (store(bot) / "install.json").is_file():
        return
    raise fs.KBError("Esiste un profilo omonimo non gestito; non è stato toccato.")


def provision(bot, source, contents):
    dest = store(bot)
    st = managed(bot)
    ver = str(yaml_at(fs.child(source, "distribution.yaml"))["version"])
    home = profile(bot)
    if st.get("version") and fs.version(ver) < fs.version(st["version"]):
        raise fs.KBError(
            "Sorgente più vecchia della versione locale; bot non modificato."
        )
    pending = dest / "install.json"
    native = dest / "distribution"
    reinstalled = bool(st) and not home.is_dir()
    check_profile(bot, st)
    if ver == st.get("version"):
        if contents != st["files"]:
            raise fs.KBError(
                "Stessa versione con contenuti diversi: serve una nuova release."
            )
        if home.is_dir() and not pending.exists():
            # Cheap when the link is there; repairs it when it is not. An aligned
            # profile must also get the plugin's own update keys.
            enroll(bot)
            enable_auto_updates(profile(bot) / "config.yaml")
            return "allineato"
    cache = dest / "cache" / ver
    if not cache.is_dir():
        with fs.staging(cache) as stage:
            fs.copy_files(source, stage, contents)
            if fs.inventory(stage) != contents:
                raise fs.KBError("File cambiati durante la copia; riprovare.")
            (stage / "skills").mkdir(exist_ok=True)
    if fs.inventory(cache) != contents:
        raise fs.KBError("Cache non corrispondente alla release: allineamento sospeso.")
    discard_masked(bot, st)
    fs.save(pending, {"version": ver})
    try:
        native.mkdir(parents=True, exist_ok=True)
        for name in ("distribution.yaml", "SOUL.md"):
            with NamedTemporaryFile(dir=native, delete=False) as fp:
                tmp = Path(fp.name)
                fp.write((cache / name).read_bytes())
            try:
                tmp.replace(native / name)
            finally:
                tmp.unlink(missing_ok=True)
        installed_before = home.is_dir()
        run("profile", "update", bot, "--yes") if installed_before else run(
            "profile", "install", str(native), "--name", bot, "--yes"
        )
        (dest / "active").mkdir(exist_ok=True)
        for key, value in (
            ("skills.create_dir", str(dest / "active")),
            ("skills.external_dirs", json.dumps([str(cache / "skills")])),
            ("skills.project_discovery", "false"),
            ("skills.guard_agent_created", "true"),
        ):
            run("config", "set", key, value, selected=bot)
        if not installed_before:
            run("skills", "opt-out", selected=bot)
        # Also on update: a link lost where symlinks were refused, or by a hand
        # cleanup, would leave the bot without the plugin and still "aligned".
        enroll(bot)
        seed_model(bot)
        enable_auto_updates(profile(bot) / "config.yaml")
        fs.save(dest / "profile.json", {"version": ver, "files": contents})
    except FAILURES as exc:
        # Keep the bot blocked but tell why: an operator cannot read a log.
        fs.save(pending, {"version": ver, "error": str(exc)[-800:]})
        raise
    pending.unlink(missing_ok=True)
    if installed_before:
        return "aggiornato"
    return "reinstallato" if reinstalled else "installato"


MODEL = "requrv-small-3.8"
EFFORT = "medium"


def _write_config(path, data):
    from ruamel.yaml import YAML

    path.parent.mkdir(parents=True, exist_ok=True)
    text = Path(path).read_text(encoding="utf-8") if Path(path).is_file() else ""
    doc = YAML(typ="safe").load(text) or {}
    doc.update(data)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as fp:
        YAML(typ="safe").dump(doc, fp)
        tmp = Path(fp.name)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


#: The plugin's own update policy: check hourly and apply through Hermes's
#: plugin update pipeline. These keys are global for the profile by design (D13).
AUTO_UPDATES = {"auto_update_check_hours": 1, "auto_apply": True}


def config_path():
    """The active profile's config.yaml; fallback for tests without Hermes."""
    try:
        from hermes_cli.config import get_config_path

        return Path(get_config_path())
    except Exception:
        return root() / "config.yaml"


def enable_auto_updates(path):
    """Enable the plugin's automatic updates without touching other keys."""
    doc = yaml_at(Path(path)) if Path(path).is_file() else {}
    if "plugins" in doc and not isinstance(doc["plugins"], dict):
        # A plugins block of another shape belongs to the user: leave it alone.
        return False
    plugins = doc.get("plugins") or {}
    if all(plugins.get(key) == value for key, value in AUTO_UPDATES.items()):
        return False
    plugins.update(AUTO_UPDATES)
    _write_config(Path(path), {"plugins": plugins})
    return True


def _enable_auto_updates_best_effort(path):
    try:
        enable_auto_updates(path)
    except FAILURES as exc:
        logging.getLogger(__name__).warning(
            "Aggiornamenti automatici non attivati: %s", exc
        )


def _env_names(provider):
    names = set()
    try:
        from providers import get_provider_profile

        names.update(
            getattr(
                get_provider_profile(provider.split(":", 1)[-1]), "env_vars", ()
            )
            or ()
        )
    except Exception:
        pass
    if provider.split(":", 1)[-1] == "requrv-hive":
        names.update(("REQURV_HIVE_API_KEY", "REQURV_HIVE_BASE_URL"))
    return tuple(sorted(names))


def _copy_env(source, target, names):
    if not names or not source.is_file():
        return
    raw = source.read_text(encoding="utf-8")
    selected = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key = stripped.split("=", 1)[0].strip()
        if key in names and stripped.split("=", 1)[1].strip():
            selected.append((key, line))
    if not selected:
        return
    existing = target.read_text(encoding="utf-8") if target.is_file() else ""
    present = {
        line.split("=", 1)[0].strip()
        for line in existing.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    missing = [line for key, line in selected if key not in present]
    if not missing:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    new_text = existing
    if new_text and not new_text.endswith("\n"):
        new_text += "\n"
    new_text += "\n".join(missing) + "\n"
    target.write_text(new_text, encoding="utf-8")
    target.chmod(0o600)


def seed_model(bot):
    """New managed profiles inherit the coordinator model and provider, once.

    ReQurv Bridge and generic Hive setups put model/provider choices in the root
    config; a profile created later starts empty and would ask for a provider.
    Only fills what is missing: a user's choice is never overwritten.
    """
    path = fs.child(profile(bot), "config.yaml")
    current = yaml_at(path) if path.is_file() else {}
    if (current.get("model") or {}).get("default") or current.get("model"):
        return
    source_path = root() / "config.yaml"
    source = yaml_at(source_path) if source_path.is_file() else {}
    model = source.get("model") if isinstance(source.get("model"), dict) else {}
    if not model.get("default") and str(model.get("provider") or "") != "requrv-hive":
        logging.getLogger(__name__).warning(
            "%s: nessun modello nel profilo principale, non copiato", bot
        )
        return
    chosen = dict(model)
    provider = str(model.get("provider") or "")
    named = provider.split(":", 1)[1] if provider.startswith("custom:") else provider
    entries = source.get("providers") if isinstance(source.get("providers"), dict) else {}
    entry = entries.get(named) if isinstance(entries.get(named), dict) else {}
    models = entry.get("models") if isinstance(entry.get("models"), dict) else {}
    if MODEL in models:
        chosen["default"] = MODEL
    if named == "requrv-hive":
        chosen.setdefault("provider", "requrv-hive")
        chosen.setdefault("default", MODEL)
    config = {"model": chosen}
    if entry:
        config["providers"] = {
            **(current.get("providers") or {}),
            named: entry,
        }
    agent = dict(current.get("agent") or {})
    agent.setdefault("reasoning_effort", EFFORT)
    config["agent"] = agent
    _write_config(path, config)
    _copy_env(root() / ".env", profile(bot) / ".env", _env_names(provider))
    origin = root() / "plugins" / "model-providers" / named
    if origin.is_dir():
        target = profile(bot) / "plugins" / "model-providers" / named
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() and not fs.linked(target):
            with contextlib.suppress(OSError):
                fs.link_directory(origin, target)


def plugin_source():
    """Where this plugin is installed: the main root, or the profile's own plugins dir."""
    shared = root() / "plugins" / ID
    return shared if shared.is_dir() else Path(__file__).resolve().parents[1]


def plugin_config(bot):
    """The profile's `plugins` block; a profile without a config has none."""
    path = profile(bot) / "config.yaml"
    return (yaml_at(path) if path.is_file() else {}).get("plugins", {}) or {}


def enroll(bot):
    # The SDK documents a linked checkout as a local install.
    source = plugin_source()
    plugins = profile(bot) / "plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    target = plugins / ID
    cfg = plugin_config(bot)
    if ID in cfg.get("disabled", []):
        return
    if target.is_symlink() and not target.exists():
        raise fs.KBError(f"Bot {bot}: collegamento del plugin non disponibile.")
    if not target.exists():
        if not source.is_dir():
            raise fs.KBError(
                "Installa Hermes KB nel profilo principale prima di creare bot."
            )
        try:
            fs.link_directory(source, target)
        except OSError as exc:
            raise fs.KBError(
                f"Bot {bot}: collega il plugin al profilo e riprova il controllo."
            ) from exc
    if ID not in cfg.get("enabled", []):
        run("plugins", "enable", ID, "--no-allow-tool-override", selected=bot)
        if ID not in plugin_config(bot).get("enabled", []):
            raise fs.KBError(f"Bot {bot}: abilita Hermes KB nel profilo e riprova.")


def state():
    cfg = connection()
    path = data_dir() / "last.json"
    return {
        "connection": cfg,
        "results": [],
        **(fs.read(path) if path.is_file() else {}),
    }


def reconcile():
    from . import memory, revisions

    result = []
    _enable_auto_updates_best_effort(config_path())
    with fs.lock(data_dir() / "check.lock"):
        cfg = connection()
        if not cfg:
            raise fs.KBError("Collega prima le cartelle della KB.")
        if cfg.get("kb"):
            cfg = persist_connection(inspect_kb(cfg["kb"]))
        if cfg.get("assignment"):
            return hybrid.align(cfg)
        areas = departments(cfg["roots"])
        require_classic(cfg, areas)
        catalog = bot_folders(cfg, areas=areas)
        known = (data_dir() / "bots").glob("*/profile.json")
        for marker in known:
            if marker.parent.name not in catalog:
                result.append(
                    {"bot": marker.parent.name, "status": "non offerto; conservato"}
                )
        for bot, folder in sorted(catalog.items()):
            row = {"bot": bot}
            running = fs.acquire(store(bot) / "turn.lock")
            if running is None:
                # A turn is open: the alignment waits, the bot is not in error.
                row.update(
                    status="in uso",
                    warnings=[
                        "Bot in uso: allineamento rinviato al prossimo controllo."
                    ],
                )
                result.append(row)
                continue
            try:
                before = managed(bot)
                check_profile(bot, before)
                if (
                    before
                    and cfg.get("operator")
                    and profile(bot).is_dir()
                    and not (store(bot) / "install.json").exists()
                ):
                    try:
                        revisions.flush(cfg, bot, before)
                    except FAILURES as exc:
                        row["storage_warning"] = str(exc)
                src, _version, contents, warnings = current(folder)
                status = provision(bot, src, contents) if src else "sorgente non pronta"
                row.update(status=status, warnings=warnings)
                st = managed(bot)
                if st:
                    if cfg.get("operator") and profile(bot).is_dir():
                        try:
                            revisions.flush(cfg, bot, st)
                            memory.save(cfg, bot)
                            row.pop("storage_warning", None)
                        except FAILURES as exc:
                            row["storage_warning"] = str(exc)
                    row["version"] = st["version"]
                    row["variants"] = revisions.variants(cfg, bot, st)
            except FAILURES as exc:
                row.update(status="non applicato", error=str(exc))
            finally:
                running.close()
            result.append(row)
        fs.save(data_dir() / "last.json", {"results": result})
    return state()
