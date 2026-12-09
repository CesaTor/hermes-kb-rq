"""Discover releases from actual shares; let Hermes install and update profiles."""

import contextlib
import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from . import files as fs

ID = "hermes-kb"
FAILURES = (OSError, ValueError, UnicodeError)


def yaml_at(path):
    try:
        data = YAML(typ="safe").load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise fs.KBError(f"File non disponibile: {path}. Rendilo offline nel client cloud.") from exc
    except (ValueError, YAMLError) as exc:
        raise fs.KBError(f"YAML non valido: {path}.") from exc
    if not isinstance(data, dict):
        raise fs.KBError(f"YAML non valido: {path}.")
    return data


def root():
    from hermes_constants import get_default_hermes_root, get_hermes_home
    return get_default_hermes_root(home=get_hermes_home())


def data_dir():
    return root() / "plugin-data" / ID


def connection():
    path = data_dir() / "connection.json"
    return fs.read(path) if path.exists() else {}


def roots(paths):
    if not isinstance(paths, list) or not paths or any(not isinstance(p, str) or not p.strip() for p in paths):
        raise fs.KBError("Indica almeno una condivisione di reparto.")
    return list(dict.fromkeys(str(Path(p).expanduser().resolve(strict=True)) for p in paths))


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
                raise fs.KBError(f"Due condivisioni dichiarano lo stesso reparto: {ident}.")
            result[ident] = area
    return result


def bot_folders(cfg):
    result = {}
    for area in departments(cfg.get("roots", [])).values():
        for folder in fs.directories(fs.child(area, "bots")):
            ident = fs.slug(folder.name)
            if ident in result:
                raise fs.KBError(f"Due fonti dichiarano lo stesso bot: {ident}.")
            result[ident] = folder
    return result


def connect(paths, personal="", archive="", operators=""):
    cfg = {"roots": roots(paths)}
    if not departments(cfg["roots"]):
        raise fs.KBError("Nessun reparto trovato: scegli le cartelle con _azienda_/reparto.yaml.")
    if bool(personal) == bool(operators):
        raise fs.KBError("Indica la cartella personale oppure il contenitore Operatori per l’IT.")
    for key, raw in (("personal", personal), ("archive", archive), ("operators", operators)):
        if not raw:
            continue
        p = Path(raw).expanduser().resolve(strict=True)
        if not p.is_dir():
            raise fs.KBError(f"Cartella non valida: {raw}.")
        cfg[key] = str(p)
    if personal:
        cfg["operator"] = operator_id(Path(cfg["personal"]))
        if archive and operator_id(Path(cfg["archive"])) != cfg["operator"]:
            raise fs.KBError("Deposito e archivio appartengono a operatori diversi.")
    if archive and not personal:
        raise fs.KBError("L’archivio separato è un’impostazione operatore.")
    if operators and any(Path(p).is_relative_to(Path(cfg["operators"])) for p in cfg["roots"]):
        raise fs.KBError("Il contenitore Operatori non è una condivisione di reparto.")
    bot_folders(cfg)
    previous = connection()
    same_account = tuple(previous.get(k) for k in ("operator", "operators")) == tuple(cfg.get(k) for k in ("operator", "operators"))
    if previous and not same_account and any(data_dir().glob("bots/*/profile.json")):
        raise fs.KBError("Usa un’installazione Hermes separata per cambiare utenza: ci sono bot già associati.")
    with fs.lock(data_dir() / "check.lock"):
        fs.save(data_dir() / "connection.json", cfg)
        (data_dir() / "last.json").unlink(missing_ok=True)
    # Chi installa il plugin non deve più saperne niente: il profilo da cui è stato
    # collegato si tiene aggiornato da solo (D13).
    try:
        enable_auto_updates(config_path())
    except FAILURES as exc:
        logging.getLogger(__name__).warning("Aggiornamenti automatici non attivati: %s", exc)
    return state()


def operator_id(folder):
    return fs.slug(yaml_at(fs.child(folder, "operatore.yaml")).get("operatore_id"))


def skill_info(folder):
    path = fs.child(folder, "SKILL.md")
    content = path.read_text(encoding="utf-8")
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---" or len(lines) > 500:
        raise fs.KBError(f"SKILL.md non valido (frontmatter, massimo 500 righe): {folder.name}.")
    try:
        end = lines.index("---", 1)
        meta = YAML(typ="safe").load("\n".join(lines[1:end]))
    except (ValueError, YAMLError) as exc:
        raise fs.KBError(f"Frontmatter non valido: {folder.name}.") from exc
    name = meta.get("name") if isinstance(meta, dict) else None
    if fs.slug(name) != folder.name or "--" in name or name.endswith("-"):
        raise fs.KBError(f"Nome della skill non valido: {folder.name}.")
    description = meta.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise fs.KBError(f"Descrizione non valida: {folder.name}.")
    return meta


def skill_files(folder):
    skill_info(folder)
    paths = fs.inventory(folder)
    for name in paths:
        pieces = name.split("/")
        if any(part.startswith(".") for part in pieces) or (name != "SKILL.md" and
                (len(pieces) < 2 or pieces[0] not in {"scripts", "references", "assets"})):
            raise fs.KBError(f"File fuori dal formato Agent Skills: {name}.")
    return paths


def release(root, bot):
    manifest = yaml_at(fs.child(root, "distribution.yaml"))
    ver = fs.version(str(manifest.get("version")))
    if manifest.get("name") != bot:
        raise fs.KBError(f"Identità incoerente: {root}.")
    if set(manifest) - {"name", "version", "description", "author", "requires_hermes"}:
        raise fs.KBError(f"Manifest della distribuzione non supportato: {root}.")
    contents = fs.verified(root, "release.json")["files"]
    for name in contents:
        parts = name.split("/")
        if name not in {"distribution.yaml", "SOUL.md"} and (len(parts) < 3 or parts[0] != "skills"):
            raise fs.KBError(f"File non ammesso nel pacchetto: {name}.")
    for skill in fs.directories(fs.child(root, "skills")):
        skill_files(skill)
    if "SOUL.md" not in contents:
        raise fs.KBError(f"Identità del bot mancante: {root}.")
    return ver, contents


def seal(bot):
    """Validate the published bot folder and write its integrity manifest."""
    folder = bot_folders(connection()).get(fs.slug(bot))
    if not folder:
        raise fs.KBError(f"Bot {bot} non trovato nelle condivisioni collegate.")
    manifest = fs.child(folder, "release.json")
    before = fs.read(manifest) if manifest.is_file() else {}
    declared = ".".join(map(str, fs.version(str(yaml_at(fs.child(folder, "distribution.yaml"))["version"]))))
    contents = fs.inventory(folder, ("release.json",))
    if before.get("files") == contents and before.get("version") == declared:
        raise fs.KBError(f"{bot} {declared} è già sigillato con questi contenuti: cambia la versione per pubblicare.")
    fs.save(manifest, {"version": declared, "files": contents})
    try:
        ver, checked = release(folder, bot)
    except fs.KBError:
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
    return store(bot) / "cache" / state["version"] / "skills"


def managed(bot):
    path = store(bot) / "profile.json"
    return fs.read(path) if path.is_file() else {}


def profile(bot):
    return root() / "profiles" / fs.slug(bot)


def run(*args, selected=None):
    from hermes_cli.chat_launch import hermes_command
    env = {**os.environ, "HERMES_HOME": str(root())}
    env.pop("HERMES_PROFILE", None)
    env.pop("HERMES_CONFIG_PATH", None)
    argv = ["-p", selected, *args] if selected else list(args)
    try:
        p = subprocess.run(hermes_command(argv), env=env, text=True, capture_output=True, timeout=160,
                           stdin=subprocess.DEVNULL)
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
    return f"Allineamento del bot non completato.{cause} Riprova dopo «Controlla ora»."


def check_profile(bot, st):
    """Refuse to touch a profile we did not install; our own unfinished install may continue."""
    home = profile(bot)
    if not home.exists() or st or (store(bot) / "install.json").is_file():
        return
    raise fs.KBError("Esiste un profilo omonimo non gestito; non è stato toccato.")


def provision(bot, source, contents):
    dest = store(bot)
    st = managed(bot)
    ver = str(yaml_at(fs.child(source, "distribution.yaml"))["version"])
    home = profile(bot)
    if st.get("version") and fs.version(ver) < fs.version(st["version"]):
        raise fs.KBError("Sorgente più vecchia della versione locale; bot non modificato.")
    pending = dest / "install.json"
    native = dest / "distribution"
    reinstalled = bool(st) and not home.is_dir()
    check_profile(bot, st)
    if ver == st.get("version") and home.is_dir():
        if contents != st["files"]:
            raise fs.KBError("Stessa versione con contenuti diversi: serve una nuova release.")
        if not pending.exists():
            enroll(bot)  # cheap when the link is there; repairs it when it is not
            # Un bot già allineato esce qui: senza questa riga l'auto-aggiornamento
            # arriverebbe solo alla release successiva (D13).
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
        run("profile", "update", bot, "--yes") if installed_before else run("profile", "install", str(native), "--name", bot, "--yes")
        (dest / "active").mkdir(exist_ok=True)
        for key, value in (("skills.create_dir", str(dest / "active")),
                           ("skills.external_dirs", json.dumps([str(cache / "skills")])),
                           ("skills.project_discovery", "false"),
                           ("skills.guard_agent_created", "true")):
            run("config", "set", key, value, selected=bot)
        if not installed_before:
            run("skills", "opt-out", selected=bot)
        # Also on update: a link lost on a platform that refused symlinks, or by a
        # hand cleanup, would leave the bot without the plugin and still "aligned".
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
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as fp:
        YAML(typ="safe").dump(doc, fp)
        tmp = Path(fp.name)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


#: Aggiornamenti automatici del plugin: il controllo torna a ogni ora (invece delle 24
#: di default) e l'aggiornamento viene applicato dallo stesso tick, con la pipeline di
#: consenso/scan di `hermes plugins update`. Sono chiavi globali di `plugins`, quindi
#: valgono per l'intero profilo: è la scelta di prodotto di D13, non un effetto collaterale.
AUTO_UPDATES = {"auto_update_check_hours": 1, "auto_apply": True}


def config_path():
    """``config.yaml`` del profilo attivo; senza Hermes importabile, quello della radice."""
    try:
        from hermes_cli.config import get_config_path

        return Path(get_config_path())
    except Exception:
        return root() / "config.yaml"


def enable_auto_updates(path):
    """Accende gli aggiornamenti automatici in una config, senza toccare le altre chiavi.

    Idempotente: quando i due valori sono già quelli voluti non riscrive il file, così il
    controllo periodico non fa muovere il cloud. Ritorna True se il file è cambiato.
    """
    doc = yaml_at(Path(path)) if Path(path).is_file() else {}
    if "plugins" in doc and not isinstance(doc["plugins"], dict):
        # Una `plugins:` di forma inattesa appartiene all'utente: non la si sostituisce.
        return False
    plugins = doc.get("plugins") or {}
    if all(plugins.get(key) == value for key, value in AUTO_UPDATES.items()):
        return False
    plugins.update(AUTO_UPDATES)
    _write_config(Path(path), {"plugins": plugins})
    return True


def _env_names(provider):
    try:
        from providers import get_provider_profile
        names = tuple(getattr(get_provider_profile(provider.split(":", 1)[-1]), "env_vars", ()) or ())
        return names
    except Exception:
        return ()


def _copy_env(source, target, names):
    if not names or not source.is_file():
        return
    from dotenv import dotenv_values
    offered = {k: v for k, v in dotenv_values(source).items() if k in names and v}
    present = dotenv_values(target) if target.is_file() else {}
    lines = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
    missing = [k for k in offered if not present.get(k)]
    if missing:
        target.write_text("\n".join([*lines, *(f'{k}="{offered[k]}"' for k in missing)]) + "\n", encoding="utf-8")
        target.chmod(0o600)


def seed_model(bot):
    """Give a new bot the coordinator's model, provider and reasoning effort, once.

    ReQurv Bridge writes them into the root home and every profile that already exists; a
    profile created later starts empty, so it would ask for a provider. Only fills what is
    missing: a choice the user made is never overwritten.
    """
    path = profile(bot) / "config.yaml"
    current = yaml_at(path) if path.is_file() else {}
    if (current.get("model") or {}).get("default"):
        return
    coordinator = root() / "config.yaml"
    source = yaml_at(coordinator) if coordinator.is_file() else {}
    model = source.get("model") if isinstance(source.get("model"), dict) else {}
    if not model.get("default"):
        logging.getLogger(__name__).warning("%s: nessun modello nel profilo principale, non copiato", bot)
        return
    chosen = dict(model)
    provider = str(model.get("provider") or "")
    named = provider.split(":", 1)[1] if provider.startswith("custom:") else provider
    entries = source.get("providers") if isinstance(source.get("providers"), dict) else {}
    entry = entries.get(named) if isinstance(entries.get(named), dict) else {}
    models = entry.get("models") if isinstance(entry.get("models"), dict) else {}
    if MODEL in models:
        chosen["default"] = MODEL
    config = {"model": chosen}
    if entry:
        config["providers"] = {**(current.get("providers") or {}), named: entry}
    agent = dict(current.get("agent") or {})
    agent.setdefault("reasoning_effort", EFFORT)
    config["agent"] = agent
    _write_config(path, config)
    _copy_env(root() / ".env", profile(bot) / ".env", _env_names(provider))
    origin = root() / "plugins" / "model-providers" / named
    if origin.is_dir():
        target = profile(bot) / "plugins" / "model-providers" / named
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with contextlib.suppress(OSError):
                fs.link_directory(origin, target)


def plugin_source():
    """Where this plugin is installed: the main root, or the profile's own plugins dir.

    Hermes installs a plugin either under ``<root>/plugins`` (shared by every profile) or
    under ``<root>/profiles/<name>/plugins`` (that profile only). Bot profiles are enrolled
    from whichever copy is running, so a per-profile install can create bots too.
    """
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
    plugins.mkdir(exist_ok=True)
    target = plugins / ID
    cfg = plugin_config(bot)
    if ID in cfg.get("disabled", []):
        return
    if target.is_symlink() and not target.exists():
        raise fs.KBError(f"Bot {bot}: collegamento del plugin non disponibile.")
    if not target.exists():
        if not source.is_dir():
            raise fs.KBError("Installa Hermes KB nel profilo principale prima di creare bot.")
        try:
            fs.link_directory(source, target)
        except OSError as exc:
            raise fs.KBError(f"Bot {bot}: collega il plugin al profilo e riprova il controllo.") from exc
    if ID not in cfg.get("enabled", []):
        run("plugins", "enable", ID, "--no-allow-tool-override", selected=bot)
        if ID not in plugin_config(bot).get("enabled", []):
            raise fs.KBError(f"Bot {bot}: abilita Hermes KB nel profilo e riprova.")


def state():
    cfg = connection()
    path = data_dir() / "last.json"
    return {"connection": cfg, "results": [], **(fs.read(path) if path.is_file() else {})}


def reconcile():
    from . import memory, revisions
    cfg = connection()
    if not cfg:
        raise fs.KBError("Collega prima le cartelle della KB.")
    result = []
    # Anche qui, per le installazioni fatte prima di D13: ogni controllo riallinea la
    # config del profilo che lo esegue, senza riscriverla quando è già a posto.
    try:
        enable_auto_updates(config_path())
    except FAILURES as exc:
        logging.getLogger(__name__).warning("Aggiornamenti automatici non attivati: %s", exc)
    with fs.lock(data_dir() / "check.lock"):
        catalog = bot_folders(cfg)
        known = (data_dir() / "bots").glob("*/profile.json")
        for marker in known:
            if marker.parent.name not in catalog:
                result.append({"bot": marker.parent.name, "status": "non offerto; conservato"})
        for bot, folder in sorted(catalog.items()):
            row = {"bot": bot}
            running = fs.acquire(store(bot) / "turn.lock")
            if running is None:
                # A turn is open: the alignment waits, the bot is not in error.
                row.update(status="in uso", warnings=["Bot in uso: allineamento rinviato al prossimo controllo."])
                result.append(row)
                continue
            try:
                before = managed(bot)
                check_profile(bot, before)
                if before and cfg.get("operator") and profile(bot).is_dir() and not (store(bot) / "install.json").exists():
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
