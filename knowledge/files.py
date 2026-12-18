"""Small filesystem primitives for synchronized, untrusted directory trees."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class KBError(ValueError):
    pass


def slug(value):
    reserved = {"default", "con", "prn", "aux", "nul"}
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", value)
        or value in reserved
        or re.fullmatch(r"(?:com|lpt)[1-9]", value)
    ):
        raise KBError(f"Identificativo non valido: {value!r}.")
    return value


def version(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}", value
    ):
        raise KBError(f"Versione non valida: {value!r}.")
    return tuple(map(int, value.split(".")))


def child(root, *parts):
    p = Path(root)
    if linked(p):
        raise KBError(f"Collegamento non ammesso: {p}.")
    for part in parts:
        if (
            not part
            or part in {".", ".."}
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', part)
            or part.endswith((".", " "))
        ):
            raise KBError(f"Componente di percorso non valido: {part!r}.")
        p = p / part
        if linked(p):
            raise KBError(f"Collegamento non ammesso: {p}.")
    return p


def linked(path):
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_reparse_tag", None) == 0xA0000003
    )  # IO_REPARSE_TAG_MOUNT_POINT


def link_directory(source, target):
    """Point `target` at `source` in the strongest form the platform gives us.

    A symlink is the honest one: the bot follows the plugin's updates. Windows
    refuses it without Developer Mode or an elevated shell, and an operator
    installing a bot is neither — a junction means the same thing and needs no
    privilege, so it is the next best. Copying is the last resort: correct, but
    frozen at the version it copied.
    """
    source, target = Path(source), Path(target)
    try:
        target.symlink_to(source, target_is_directory=True)
        return "symlink"
    except OSError:
        if target.is_symlink() or target.exists():
            raise
    if os.name == "nt":
        try:
            subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(target), str(source)],
                check=True,
                capture_output=True,
            )
        except (OSError, subprocess.SubprocessError):
            if target.is_symlink() or target.exists():
                shutil.rmtree(target, ignore_errors=True)
        else:
            return "junction"
    shutil.copytree(source, target)
    return "copy"


def checked_stat(path):
    info = path.stat(follow_symlinks=False)
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_reparse_tag", None) == 0xA0000003
    ):
        raise KBError(f"Collegamento non ammesso: {path}.")
    if (
        getattr(info, "st_flags", 0) & 0x40000000
        or getattr(info, "st_file_attributes", 0) & 0x1000
    ):
        raise KBError(f"Scaricare offline: {path}.")
    return info


def read_text(path):
    if not stat.S_ISREG(checked_stat(path).st_mode):
        raise KBError(f"File non regolare: {path}.")
    return path.read_text(encoding="utf-8-sig")


def read(path):
    value = json.loads(read_text(path))
    if not isinstance(value, dict):
        raise KBError(f"Documento non valido: {path.name}.")
    return value


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".kb-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(value, fp, ensure_ascii=False, indent=2, sort_keys=True)
            fp.write("\n")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def directories(path):
    """Real subdirectories; `_`/`.` are templates or metadata, unreadable placeholders are skipped."""
    try:
        if not path.is_dir():
            return []
        entries = list(path.iterdir())
    except OSError:
        return []
    found = []
    for p in entries:
        try:
            if not p.name.startswith((".", "_")) and p.is_dir() and not linked(p):
                found.append(p)
        except OSError:
            continue
    return sorted(found)


NOISE = {".DS_Store", "desktop.ini", "Thumbs.db"}


def noise(name):
    """Client and desktop metadata that is never part of a package."""
    return name in NOISE or name.startswith(("._", "~$", ".~lock"))


def inventory(root, omit=()):
    if not root.is_dir() or linked(root):
        raise KBError(f"Cartella non disponibile: {root}.")
    files = {}

    def walk(directory):
        names = set()
        for p in sorted(directory.iterdir()):
            if noise(p.name) or (directory == root and p.name in omit):
                continue
            child(directory, p.name)
            folded = p.name.casefold()
            if folded in names:
                raise KBError(f"Nomi incompatibili tra filesystem: {p}.")
            names.add(folded)
            info = checked_stat(p)
            if stat.S_ISDIR(info.st_mode):
                walk(p)
            elif stat.S_ISREG(info.st_mode):
                with p.open("rb") as fp:
                    files[p.relative_to(root).as_posix()] = hashlib.file_digest(
                        fp, "sha256"
                    ).hexdigest()
            else:
                raise KBError(f"File non regolare: {p}.")

    walk(root)
    return files


def verified(root, manifest):
    data = read(child(root, manifest))
    files = inventory(root, (manifest,))
    declared = data.get("files")
    if not files or declared != files:
        raise KBError(
            f"Copia incompleta o modificata: {root}.{differences(declared, files)}"
        )
    return data


def differences(declared, found):
    """Name the files that make a copy differ, so support does not have to guess."""
    if not isinstance(declared, dict):
        return " Manca l’elenco dei file nel manifesto."
    missing = sorted(set(declared) - set(found))
    extra = sorted(set(found) - set(declared))
    changed = sorted(k for k in set(found) & set(declared) if declared[k] != found[k])
    parts = []
    for label, names in (
        ("mancano", missing),
        ("in più", extra),
        ("modificati", changed),
    ):
        if names:
            shown = ", ".join(names[:4]) + (
                f" e altri {len(names) - 4}" if len(names) > 4 else ""
            )
            parts.append(f"{label}: {shown}")
    return f" {'; '.join(parts)}." if parts else " Contenuto non corrispondente."


def copy_files(source, dest, files):
    for name in files:
        parts = name.split("/")
        target = child(dest, *parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(child(source, *parts), target)


@contextmanager
def staging(dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".kb-", dir=dest.parent) as tmp:
        stage = Path(tmp) / "payload"
        stage.mkdir()
        yield stage
        if dest.exists() or dest.is_symlink():
            raise KBError(f"Destinazione già presente: {dest}.")
        stage.rename(dest)


def acquire(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = path.open("a+b")
    try:
        if os.name == "nt":  # select the OS file-lock primitive, not a feature gate
            if path.stat().st_size == 0:
                fd.write(b"\0")
                fd.flush()
            fd.seek(0)
            msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fd.close()
        return None
    return fd


@contextmanager
def lock(path):
    fd = acquire(path)
    if fd is None:
        raise KBError("Operazione già in corso. Riprova tra poco.")
    with fd:
        yield
