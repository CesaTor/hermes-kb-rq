"""One active variant per skill, immutable revisions, and IT-only closure by filesystem ACL."""

import difflib
import hashlib
import shutil
import uuid
from pathlib import Path

from . import files as fs
from . import library as lib


def history(personal, bot):
    return fs.child(Path(personal), "storico", fs.slug(bot))


def heads_path(bot):
    return lib.store(bot) / "heads.json"


def heads(bot):
    path = heads_path(bot)
    return fs.read(path) if path.is_file() else {}


def active(bot, skill):
    return fs.child(lib.store(bot), "active", fs.slug(skill))


def prepare(bot, skill, st):
    target = active(bot, skill)
    if target.is_dir():
        return
    source = fs.child(lib.official(bot, st), skill)
    files = lib.skill_files(source)
    with fs.staging(target) as stage:
        fs.copy_files(source, stage, files)
        if fs.inventory(stage) != files:
            raise fs.KBError("La skill ufficiale è cambiata durante la copia.")
        fs.save(lib.store(bot) / "prepared" / f"{skill}.json", {"files": files})


def capture(cfg, bot, skill, st):
    fs.slug(skill)
    if not cfg.get("operator") or not active(bot, skill).is_dir():
        return
    variant = active(bot, skill)
    files = lib.skill_files(variant)
    marker = lib.store(bot) / "prepared" / f"{skill}.json"
    if marker.is_file():
        if fs.read(marker)["files"] == files:
            return
        marker.unlink()
    official = fs.child(lib.official(bot, st), skill)
    previous = heads(bot).get(skill, "")
    if previous:
        last = revision(journal(bot, skill, previous), cfg["operator"], bot, skill)
        if last["files"] == files:
            return
    elif official.is_dir() and lib.skill_files(official) == files:
        return
    rev = uuid.uuid4().hex
    meta = {"operator": cfg["operator"], "bot": bot, "skill": skill, "revision": rev,
            "previous": previous, "base": last["base"] if previous else st["version"], "files": files}
    target = journal(bot, skill, rev)
    with fs.staging(target) as stage:
        fs.copy_files(variant, stage, files)
        if fs.inventory(stage) != files:
            raise fs.KBError("La skill è cambiata durante la copia; riprovare al prossimo controllo.")
        fs.save(stage / "revision.json", meta)
    fs.save(heads_path(bot), {**heads(bot), skill: rev})
    deliver(cfg, target, meta)


def journal(bot, skill, rev):
    return fs.child(lib.store(bot), "journal", fs.slug(skill), fs.slug(rev))


def revision(path, operator, bot, skill):
    data = fs.verified(path, "revision.json")
    if (data.get("operator"), data.get("bot"), data.get("skill"), data.get("revision")) != (operator, bot, skill, path.name):
        raise fs.KBError(f"Identità incoerente: {path}.")
    fs.slug(path.name)
    if data.get("previous"):
        fs.slug(data["previous"])
    fs.version(data.get("base"))
    if not data["files"].get("SKILL.md"):
        raise fs.KBError("La revisione non contiene SKILL.md.")
    return data


def valid_closure(path, operator, bot, skill):
    decision = fs.read(fs.child(path, "closure.json"))
    meta = fs.read(fs.child(path, "revision.json"))
    if (meta.get("operator"), meta.get("bot"), meta.get("skill"), meta.get("revision")) != (operator, bot, skill, path.name):
        raise fs.KBError(f"Chiusura riferita a un’altra revisione: {path}.")
    if (not isinstance(meta.get("files"), dict) or not meta["files"].get("SKILL.md")
            or fs.inventory(path, ("revision.json", "closure.json")) != meta["files"]):
        raise fs.KBError(f"Chiusura incompleta: {path}.")
    if decision.get("revision") != path.name or not isinstance(decision.get("covered"), list):
        raise fs.KBError(f"Chiusura non valida: {path}.")
    if path.name not in decision["covered"] or any(not fs.slug(v) for v in decision["covered"]):
        raise fs.KBError(f"Chiusura incompleta: {path}.")
    wait = decision.get("wait_version", "")
    if wait:
        fs.version(wait)
    return decision


def decisions(personal, operator, bot, skill):
    path = fs.child(history(personal, bot), "gestite", skill)
    for folder in fs.directories(path):
        try:
            yield valid_closure(folder, operator, bot, skill)
        except lib.FAILURES:
            # The cloud can deliver the directory before its files.
            continue


def deliver(cfg, source, meta):
    bot, skill, rev = (meta[k] for k in ("bot", "skill", "revision"))
    if not Path(cfg["personal"]).is_dir() or lib.operator_id(Path(cfg["personal"])) != cfg["operator"]:
        raise fs.KBError("Storico operatore non disponibile; copia conservata sul computer.")
    archive = cfg.get("archive", cfg["personal"])
    if any(rev in d["covered"] for d in decisions(archive, cfg["operator"], bot, skill)):
        return
    target = fs.child(history(cfg["personal"], bot), "skills", skill, rev)
    if target.exists():
        if revision(target, cfg["operator"], bot, skill) != meta:
            raise fs.KBError("Conflitto nella consegna di una revisione.")
        return
    with fs.staging(target) as stage:
        fs.copy_files(source, stage, meta["files"])
        if fs.inventory(stage) != meta["files"]:
            raise fs.KBError("Revisione incompleta: non consegnata.")
        fs.save(stage / "revision.json", meta)


def flush(cfg, bot, st):
    errors = []
    for skill in fs.directories(lib.store(bot) / "active"):
        try:
            capture(cfg, bot, skill.name, st)
        except lib.FAILURES as exc:
            errors.append(str(exc))
    known = heads(bot)
    archive = cfg.get("archive", cfg["personal"])
    for skill, head in list(known.items()):
        closed = list(decisions(archive, cfg["operator"], bot, skill))
        covered = {v for d in closed for v in d["covered"]}
        pending = head
        seen = set()
        chain = []
        while pending and pending not in covered and pending not in seen:
            seen.add(pending)
            snap = journal(bot, skill, pending)
            meta = revision(snap, cfg["operator"], bot, skill)
            chain.append((snap, meta))
            pending = meta.get("previous", "")
        for snap, meta in reversed(chain):
            try:
                deliver(cfg, snap, meta)
            except lib.FAILURES as exc:
                errors.append(str(exc))
                break
        waits = [d["wait_version"] for d in closed if head in d["covered"] and d.get("wait_version")]
        if head in covered and all(fs.version(st["version"]) >= fs.version(v) for v in waits):
            variant = active(bot, skill)
            if variant.is_dir():
                current = revision(journal(bot, skill, head), cfg["operator"], bot, skill)
                if lib.skill_files(variant) != current["files"]:
                    continue
                # The verified copy stays in the journal and on the share even if cleanup is interrupted.
                path = lib.store(bot) / (".closed-" + uuid.uuid4().hex)
                variant.rename(path)
                shutil.rmtree(path)
            del known[skill]
            fs.save(heads_path(bot), known)
    if errors:
        raise fs.KBError(errors[0])


def variants(cfg, bot, st):
    """What the operator is really running, on top of the certified set.

    `pending` means the latest revision is not covered by a closure yet: the bot
    is still on the personal copy while status may say the version is aligned.
    """
    rows = []
    personal, operator = cfg.get("personal", ""), cfg.get("operator", "")
    archive = cfg.get("archive") or personal
    known = heads(bot)
    for folder in fs.directories(lib.store(bot) / "active"):
        head, base, pending = known.get(folder.name, ""), "", True
        if head:
            try:
                base = revision(journal(bot, folder.name, head), operator, bot, folder.name).get("base", "")
            except lib.FAILURES:
                base = ""
        if personal and operator:
            try:
                pending = head not in {v for d in decisions(archive, operator, bot, folder.name) for v in d["covered"]}
            except lib.FAILURES:
                pending = True
        rows.append({"skill": folder.name, "revision": head, "base": base, "pending": pending})
    return sorted(rows, key=lambda row: row["skill"])


def prepared(bot):
    directory = lib.store(bot) / "prepared"
    return {p.stem for p in directory.glob("*.json")}


def clean_prepared(bot):
    for name in prepared(bot):
        marker = lib.store(bot) / "prepared" / f"{name}.json"
        path = active(bot, name)
        try:
            if path.is_dir() and lib.skill_files(path) == fs.read(marker)["files"]:
                shutil.rmtree(path)
        except lib.FAILURES:
            # A malformed copy is not a preparation to discard; keep it for the IT.
            continue
        marker.unlink(missing_ok=True)


def people(cfg):
    if not cfg.get("operators"):
        raise fs.KBError("Questa installazione non è collegata al contenitore Operatori dell’IT.")
    root = Path(cfg["operators"])
    if not root.is_dir():
        raise fs.KBError("Il contenitore Operatori non è disponibile.")
    result = {}
    for p in fs.directories(root):
        try:
            marker = fs.child(p, "operatore.yaml")
        except OSError:
            continue  # a folder the cloud has not downloaded yet
        if not marker.is_file():
            continue
        operator = lib.operator_id(p)
        if operator in result:
            raise fs.KBError(f"Due cartelle hanno l’identificativo {operator}.")
        result[operator] = p
    return result


def proposals():
    cfg = lib.connection()
    catalog = lib.bot_folders(cfg)
    rows = []
    issues = []
    for operator, personal in people(cfg).items():
        for bot in catalog:
            for group in fs.directories(fs.child(history(personal, bot), "skills")):
                try:
                    skill = fs.slug(group.name)
                    closed = {v for d in decisions(personal, operator, bot, skill) for v in d["covered"]}
                    pending = {}
                    for p in fs.directories(group):
                        try:
                            data = revision(p, operator, bot, skill)
                        except lib.FAILURES as exc:
                            issues.append(str(exc))
                            continue
                        if p.name not in closed:
                            pending[p.name] = data
                    predecessors = {m.get("previous") for m in pending.values()}
                    tips = [m for r, m in pending.items() if r not in predecessors]
                    for ident in pending:
                        chain = set()
                        while ident in pending:
                            if ident in chain:
                                raise fs.KBError("Successione delle revisioni non valida.")
                            chain.add(ident)
                            ident = pending[ident].get("previous")
                    for m in tips:
                        rows.append({**{k: m[k] for k in ("operator", "bot", "skill", "revision", "base")},
                                     "parallel": len(tips) > 1})
                except lib.FAILURES as exc:
                    issues.append(str(exc))
    return {"proposals": rows, "warnings": issues}


def lookup(cfg, operator, bot, skill, rev):
    operator, bot, skill, rev = map(fs.slug, (operator, bot, skill, rev))
    persons = people(cfg)
    bots = lib.bot_folders(cfg)
    if operator not in persons or bot not in bots:
        raise fs.KBError("Operatore o bot non trovato nelle condivisioni collegate.")
    personal = persons[operator]
    path = fs.child(history(personal, bot), "skills", skill, rev)
    selected = revision(path, operator, bot, skill)
    validate_files(path, selected, skill)
    folder = bots[bot]
    official, version, content, issues = lib.current(folder)
    if issues or not official:
        raise fs.KBError("La versione ufficiale non è completamente sincronizzata.")
    return personal, path, selected, official, version, content


def validate_files(path, selected, skill):
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / skill
        fs.copy_files(path, p, selected["files"])
        if lib.skill_files(p) != selected["files"]:
            raise fs.KBError("La copia proposta è cambiata.")


def review(operator, bot, skill, rev):
    _, path, data, official, version, content = lookup(lib.connection(), operator, bot, skill, rev)
    prior = fs.child(official, "skills", skill)
    old = lib.skill_files(prior) if prior.is_dir() else {}
    result = []
    for name in sorted(set(old) | set(data["files"])):
        if old.get(name) == data["files"].get(name):
            continue
        try:
            before = fs.child(prior, *name.split("/")).read_text(encoding="utf-8").splitlines() if name in old else []
            after = fs.child(path, *name.split("/")).read_text(encoding="utf-8").splitlines() if name in data["files"] else []
            diff = "\n".join(difflib.unified_diff(before, after, fromfile="Ufficiale", tofile="Proposta", lineterm=""))
        except UnicodeError:
            diff = "File binario modificato: esaminarlo separatamente."
        result.append({"file": name, "diff": diff[:16000], "truncated": len(diff) > 16000})
    return {"version": version, "base": data["base"], "files": result,
            "digest": fingerprint(data), "official_digest": fingerprint(content)}


def fingerprint(data):
    import json
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def publish(folder, content, proposal, snapshot, skill):
    """Write the approved skill into the published bot folder and bump its patch version."""
    manifest = lib.yaml_at(fs.child(folder, "distribution.yaml"))
    major, minor, patch = fs.version(str(manifest["version"]))
    ver = f"{major}.{minor}.{patch + 1}"
    prefix = f"skills/{skill}/"
    keep = {name: digest for name, digest in content.items() if not name.startswith(prefix)}
    expected = {**keep, **{prefix + name: digest for name, digest in snapshot["files"].items()}}
    from ruamel.yaml import YAML
    with (folder / "distribution.yaml").open("w", encoding="utf-8") as fp:
        YAML(typ="safe").dump({**manifest, "version": ver}, fp)
    fs.copy_files(proposal, fs.child(folder, "skills", skill), snapshot["files"])
    for name in fs.inventory(fs.child(folder, "skills", skill)):
        if name not in snapshot["files"]:
            fs.child(fs.child(folder, "skills", skill), *name.split("/")).unlink()
    written = fs.inventory(folder, ("release.json",))
    if {k: v for k, v in written.items() if k != "distribution.yaml"} != {k: v for k, v in expected.items() if k != "distribution.yaml"}:
        raise fs.KBError("I file sono cambiati durante la pubblicazione. Riapri la proposta.")
    fs.save(fs.child(folder, "release.json"), {"version": ver, "files": written})
    lib.release(folder, manifest["name"])
    return ver


def close(operator, bot, skill, rev, expected_version, digest, official_digest, publish_change=False):
    cfg = lib.connection()
    with fs.lock(lib.data_dir() / "review.lock"):
        personal, path, chosen, official, version, content = lookup(cfg, operator, bot, skill, rev)
        if version != expected_version or fingerprint(chosen) != digest or fingerprint(content) != official_digest:
            raise fs.KBError("La proposta o la versione ufficiale è cambiata. Riapri il confronto.")
        grouped = history(personal, bot)
        target = fs.child(grouped, "gestite", skill, rev)
        closed = list(decisions(personal, operator, bot, skill))
        covered = {v for d in closed for v in d["covered"]}
        if rev in covered or target.exists():
            raise fs.KBError("Questa revisione è già gestita o non ancora sincronizzata.")
        chain = []
        item = chosen
        while item["revision"] not in covered:
            current = item["revision"]
            if any(p.name == current for p in chain):
                raise fs.KBError("Successione delle revisioni non valida.")
            chain.append(fs.child(grouped, "skills", skill, current))
            prev = item.get("previous")
            if not prev or prev in covered:
                break
            prior = fs.child(grouped, "skills", skill, prev)
            # A missing predecessor must not let us archive an unrelated branch.
            if not prior.is_dir():
                chain.append(prior)
                break
            item = revision(prior, operator, bot, skill)
        receipt = fs.child(lib.data_dir(), "pending-closures", operator, bot, skill, rev + ".json")
        inherited = [d["wait_version"] for d in closed if item.get("previous") in d["covered"] and d.get("wait_version")]
        if receipt.is_file():
            previous = fs.read(receipt)
            if previous.get("digest") != digest:
                raise fs.KBError("La revisione pubblicata è cambiata. Verificare lo storico prima di chiuderla.")
            inherited.append(previous["version"])
        if publish_change:
            prefix = f"skills/{skill}/"
            current = {name[len(prefix):]: hash_ for name, hash_ in content.items() if name.startswith(prefix)}
            published = version if current == chosen["files"] else publish(official, content, path, chosen, skill)
            fs.save(receipt, {"digest": digest, "version": published})
            inherited.append(published)
        wait = max(inherited, key=fs.version, default="")
        decision = {"revision": rev, "covered": [p.name for p in chain], "wait_version": wait}
        warnings = archive_one(path, target, chosen, decision)
        receipt.unlink(missing_ok=True)
        for prior in chain[1:]:
            if prior.is_dir():
                try:
                    meta = revision(prior, operator, bot, skill)
                    warnings.extend(archive_one(prior, fs.child(grouped, "gestite", skill, prior.name), meta,
                                                {"revision": prior.name, "covered": [prior.name], "wait_version": wait}))
                except lib.FAILURES as exc:
                    # The verified closure already covers this predecessor; the original is still safe.
                    warnings.append(str(exc))
        return {"managed": rev, "version": wait, "warnings": warnings}


def archive_one(source, dest, meta, decision):
    with fs.staging(dest) as stage:
        fs.copy_files(source, stage, meta["files"])
        if fs.inventory(stage) != meta["files"]:
            raise fs.KBError("Archivio incompleto; il deposito non è stato rimosso.")
        fs.save(stage / "revision.json", meta)
        fs.save(stage / "closure.json", decision)
    try:
        shutil.rmtree(source)
    except OSError as exc:
        return [f"Archivio verificato, rimozione della copia in origine non riuscita: {exc}"]
    return []
