"""Prova C. Logica condivisa: il modulo library locale fornisce il provisioning."""

import hashlib
import json
from pathlib import Path

from . import files as fs


def names(values):
    if not isinstance(values, list):
        raise fs.KBError("Attesa una lista di identificativi.")
    return {fs.slug(s) for s in values}


def compose(rules, requests):
    """Compilazione IT: non trasferire al client ruoli o assegnazioni di altri."""
    result = {}
    for bot, req in requests.items():
        definition = rules.get("bots", {}).get(fs.slug(bot))
        if not definition:
            raise fs.KBError(f"Bot sconosciuto: {bot}")
        required = names(rules.get("comuni", [])) | names(definition.get("base", []))
        selected = names(req.get("aggiungi", []))
        for role in names(req.get("ruoli", [])):
            if role not in rules.get("ruoli", {}):
                raise fs.KBError(f"Alias sconosciuto: {role}")
            selected |= names(rules["ruoli"][role])
        result[bot] = {"reparto": fs.slug(definition.get("reparto")),
                       "skills": sorted(required | (selected - names(req.get("escludi", []))))}
    return result


def plan(roots, assignment, personal):
    from . import library as lib

    delivery, outbox = Path(assignment), Path(personal)
    shares = [p.resolve(strict=True) for p in (delivery, outbox, *map(Path, roots))]
    for i, folder in enumerate(shares):
        if any(folder.is_relative_to(p) or p.is_relative_to(folder) for p in shares[:i]):
            raise fs.KBError("Radici annidate o duplicate: separare le condivisioni.")
    sealed = assignment_files(delivery)
    doc = lib.yaml_at(fs.child(delivery, "operatore.yaml"))
    person = fs.slug(doc.get("operatore_id"))
    if person != lib.operator_id(outbox):
        raise fs.KBError("Deposito di un altro operatore.")
    if (doc.get("schema") != 1 or type(doc.get("revisione")) is not int or doc["revisione"] < 1
            or not isinstance(doc.get("bots"), dict) or not doc["bots"]):
        raise fs.KBError("Manifesto operatore incompleto.")
    areas = lib.departments(roots)
    if len(areas) != len(roots) or set(areas.values()) != set(map(Path, roots)):
        raise fs.KBError("Indica solo le singole biblioteche con reparto.yaml.")
    seals = {delivery: {k.removeprefix("skills/"): v for k, v in sealed.items() if k.startswith("skills/")}}
    catalog = lib.bot_folders({"roots": roots})
    result = {}
    for bot, spec in doc["bots"].items():
        if not isinstance(spec, dict):
            raise fs.KBError("Configurazione bot non valida.")
        dept = fs.slug(spec.get("reparto"))
        for key in ("sistema", dept):
            if key not in areas or not fs.child(areas[key], "conoscenza").is_dir():
                raise fs.KBError(f"Biblioteca o conoscenza non disponibile: {key}")
            if areas[key] not in seals:
                seals[areas[key]] = fs.verified(fs.child(areas[key], "skills"), "release.json")["files"]
        source = fs.child(areas[dept], "bots", fs.slug(bot))
        if catalog.get(bot) != source:
            raise fs.KBError(f"Bot non disponibile: {bot}")
        _, contents = lib.release(source, bot)
        if set(contents) != {"SOUL.md", "distribution.yaml"}:
            raise fs.KBError("Separare le skill dal pacchetto del bot per il formato ibrido.")
        candidates = [areas["sistema"], areas[dept], delivery]
        skills = {}
        for name in sorted(names(spec.get("skills"))):
            options = [fs.child(area, "skills", name) for area in candidates]
            matches = [p for p in options if p.is_dir()]
            if len(matches) != 1:
                raise fs.KBError(f"Skill assente o ambigua: {name}")
            folder = matches[0]
            files = lib.skill_files(folder)
            if any(seals[folder.parent.parent].get(f"{name}/{k}") != v for k, v in files.items()):
                raise fs.KBError(f"Skill cambiata dopo la verifica: {name}")
            skills[name] = (folder, files)
        result[bot] = {"source": source, "contents": contents, "skills": skills,
                       "knowledge": {k: str(fs.child(areas[k], "conoscenza")) for k in ("sistema", dept)}}
    if assignment_files(delivery) != sealed:
        raise fs.KBError("Assegnazione cambiata durante la verifica.")
    return {"manifest": sealed, "operator": person, "revision": doc["revisione"], "bots": result}


def check_revision(previous, current):
    if previous.get("operator", current["operator"]) != current["operator"]:
        raise fs.KBError("Operatore diverso da quello collegato.")
    revision = previous.get("revision", 0)
    if revision > current["revision"] or (revision == current["revision"] and previous["manifest"] != current["manifest"]):
        raise fs.KBError("Revisione precedente o riutilizzata con contenuti differenti.")


def connect(roots, assignment, personal):
    from . import library as lib

    def directory(raw):
        path = Path(raw).expanduser().resolve(strict=True)
        home = lib.root().resolve()
        if not path.is_dir() or path.is_relative_to(home) or home.is_relative_to(path):
            raise fs.KBError("Usare cartelle esterne al profilo.")
        return str(path)

    cfg = {"roots": [directory(p) for p in roots], "assignment": directory(assignment), "personal": directory(personal)}
    with fs.lock(lib.data_dir() / "check.lock"):
        current = plan(**cfg)
        cfg["operator"] = current["operator"]
        previous = lib.connection()
        if previous and previous != cfg:
            raise fs.KBError("Usare un ambiente di prova separato con un solo operatore.")
        if not previous and any(lib.data_dir().glob("bots/*/profile.json")):
            raise fs.KBError("Questa prova richiede un ambiente nuovo.")
        fs.save(lib.data_dir() / "connection.json", cfg)
    lib._enable_auto_updates_best_effort(lib.config_path())
    return lib.state()


def align(cfg):
    """Chiamato con check.lock già acquisito. Nessuna pubblicazione sul cloud."""
    from . import library as lib
    from . import memory, revisions

    current = plan(cfg["roots"], cfg["assignment"], cfg["personal"])
    if cfg["operator"] != current["operator"]:
        raise fs.KBError("Operatore diverso da quello collegato.")
    marker = lib.data_dir() / "assegnazione.json"
    check_revision(fs.read(marker) if marker.exists() else {}, current)
    fs.save(marker, {k: current[k] for k in ("operator", "revision", "manifest")})
    rows = []
    for bot, spec in current["bots"].items():
        row = {"bot": bot}
        rows.append(row)
        lock = fs.acquire(lib.store(bot) / "turn.lock")
        if lock is None:
            row.update(status="in uso")
            continue
        with lock:
            try:
                before = lib.managed(bot)
                lib.check_profile(bot, before)
                revoked = [p for p in fs.directories(lib.store(bot) / "active") if p.name not in spec["skills"]]
                if revoked and before:
                    # Acquisisci le ultime modifiche e gli esiti IT sulla vista ancora in uso.
                    revisions.flush(cfg, bot, before)
                if any(p.exists() for p in revoked):
                    raise fs.KBError("Variante locale non più assegnata: serve revisione IT.")
                view = materialize(lib.store(bot), spec["skills"])
                status = lib.provision(bot, spec["source"], spec["contents"])
                desired = [str(view)]
                config = lib.yaml_at(lib.profile(bot) / "config.yaml")
                if config.get("skills", {}).get("external_dirs") != desired:
                    lib.run("config", "set", "skills.external_dirs", json.dumps(desired), selected=bot)
                    if lib.yaml_at(lib.profile(bot) / "config.yaml")["skills"].get("external_dirs") != desired:
                        raise fs.KBError("Il profilo non ha recepito la vista di skill.")
                if status == "allineato" and before.get("view") != view.name:
                    status = "aggiornato"
                state = dict(lib.managed(bot), view=view.name, knowledge=spec["knowledge"], revision=current["revision"])
                if state != lib.managed(bot):
                    fs.save(lib.store(bot) / "profile.json", state)
                row.update(status=status, version=state["version"], revisione=current["revision"], skills=sorted(spec["skills"]))
                revisions.flush(cfg, bot, state)
                memory.save(cfg, bot)
                row["variants"] = revisions.variants(cfg, bot, state)
            except lib.FAILURES as exc:
                row.update(status="non applicato", error=str(exc))
    for marker in lib.data_dir().glob("bots/*/profile.json"):
        if marker.parent.name not in current["bots"]:
            rows.append({"bot": marker.parent.name, "status": "non offerto; conservato"})
    fs.save(lib.data_dir() / "last.json", {"results": rows})
    return lib.state()


def materialize(store, skills):
    files = {f"{name}/{k}": v for name, (_, items) in skills.items() for k, v in items.items()}
    key = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    target = fs.child(store, "views", key)
    if not target.exists():
        with fs.staging(target) as stage:
            for name, (folder, items) in skills.items():
                fs.copy_files(folder, fs.child(stage, name), items)
            if fs.inventory(stage) != files:
                raise fs.KBError("Una skill è cambiata durante la copia.")
    if fs.inventory(target) != files:
        raise fs.KBError("Vista locale alterata.")
    return target


def read_card(state, area, name):
    root = state.get("knowledge", {}).get(fs.slug(area))
    if not root:
        raise fs.KBError("Raccolta non assegnata al bot.")
    path = fs.child(Path(root), fs.slug(name) + ".md")
    if not path.is_file() or path.stat().st_size > 65536:
        raise fs.KBError("Scheda non disponibile o troppo grande.")
    return path.read_text(encoding="utf-8-sig")


def register_reader(ctx, current):
    _, state, cfg = current()
    if not cfg.get("assignment") or not state.get("knowledge"):
        return

    def read(args, **_):
        try:
            _, latest, _cfg = current()
            if not args.get("scheda"):
                return json.dumps({"raccolte": {area: sorted(p.stem for p in fs.child(Path(root)).glob("*.md") if not fs.linked(p))
                                               for area, root in latest.get("knowledge", {}).items()}})
            return json.dumps({"testo": read_card(latest, args.get("area"), args.get("scheda"))}, ensure_ascii=False)
        except (OSError, ValueError) as exc:
            return json.dumps({"error": str(exc)})

    ctx.register_tool(name="kb_leggi", toolset="hermes-kb", handler=read,
                      description="Elenca le schede disponibili o leggi una scheda con area e nome senza estensione.",
                      schema={"type": "object", "properties": {"area": {"type": "string"}, "scheda": {"type": "string"}}})


def assignment_files(folder):
    # Gli esiti sono messaggi separati, non una nuova versione del profilo.
    seal = fs.read(fs.child(folder, "release.json"))
    items = fs.inventory(folder, ("release.json", "esiti"))
    if items != seal.get("files") or "operatore.yaml" not in items:
        raise fs.KBError("Consegna incompleta o alterata.")
    return items


def archive(cfg, vault, bot, skill, revision):
    """Lato IT: archivio e ricevuta di scarto, non pubblicazione automatica."""
    from . import library as lib
    from . import revisions as rev

    delivery = Path(cfg["assignment"])
    person = fs.slug(cfg["operator"])
    if lib.operator_id(delivery) != person or lib.operator_id(Path(cfg["personal"])) != person:
        raise fs.KBError("Destinatario errato.")
    root = vault.resolve(strict=True)
    for path in [*cfg["roots"], cfg["personal"], cfg["assignment"]]:
        share = Path(path).resolve(strict=True)
        if root.is_relative_to(share) or share.is_relative_to(root):
            raise fs.KBError("Archivio non separato dalle condivisioni.")
    src = fs.child(rev.history(cfg["personal"], bot), "skills", fs.slug(skill), fs.slug(revision))
    meta = rev.revision(src, person, bot, skill)
    dest = fs.child(root, person, bot, skill, revision)
    if not dest.exists():
        with fs.staging(dest) as stage:
            fs.copy_files(src, stage, meta["files"])
            if fs.inventory(stage) != meta["files"]:
                raise fs.KBError("Revisione non disponibile.")
            fs.save(stage / "revision.json", meta)
    if rev.revision(dest, person, bot, skill) != meta:
        raise fs.KBError("Archivio incoerente.")
    receipt = {"operator": person, "bot": bot, "skill": skill, "revision": revision, "esito": "archiviata", "files": meta["files"]}
    fs.save(fs.child(delivery, "esiti", revision + ".json"), receipt)


def receipts(cfg, operator, bot, skill):
    from . import library as lib
    from . import revisions as rev

    root = Path(cfg["assignment"])
    if cfg["operator"] != operator or lib.operator_id(root) != operator:
        raise fs.KBError("Operatore diverso da quello collegato.")
    for path in fs.child(root, "esiti").glob("*.json"):
        try:
            rid = fs.slug(path.stem)
            receipt = fs.read(fs.child(root, "esiti", path.name))
            if (receipt.get("operator"), receipt.get("bot"), receipt.get("skill"), receipt.get("revision"), receipt.get("esito")) != (
                    operator, bot, skill, rid, "archiviata"):
                continue
            meta = rev.revision(rev.journal(bot, skill, rid), operator, bot, skill)
            if receipt.get("files") == meta["files"]:
                yield {"covered": [rid]}
        except lib.FAILURES:
            continue  # Un esito parziale o senza riscontro locale non chiude nulla.
