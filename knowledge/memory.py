"""Memoria dei bot gestiti: una copia durevole accanto allo storico delle skill.

La memoria vive nel profilo Hermes (``memories/MEMORY.md`` e ``memories/USER.md``) e da
lì non si sposta: il plugin ne tiene una copia **solo** per i bot che ha installato lui
(``plugin-data/<plugin>/bots/<bot>/profile.json``) e **solo** su un'utenza operatore,
dentro la cartella personale dell'operatore, in ``storico/<bot>/memoria/``.

Non è conoscenza aziendale: non viene pubblicata, non entra in ``gestite/``, non viene
letta da nessun altro percorso del plugin e nessun altro bot la vede. Serve a due cose
sole: non perdere la memoria quando il profilo sparisce, e poterla rileggere.
"""

import hashlib
import os
import tempfile
from pathlib import Path

from . import files as fs
from . import library as lib

FILES = ("MEMORY.md", "USER.md")
MANIFEST = "memoria.json"
# Un MEMORY.md oltre questo limite non è memoria curata: meglio non copiarla che
# spostare byte a caso dentro una cartella sincronizzata.
LIMIT = 64 * 1024


def folder(cfg, bot):
    """``storico/<bot>/memoria`` nella cartella personale dell'operatore."""
    from . import revisions

    return fs.child(revisions.history(cfg["personal"], bot), "memoria")


def save(cfg, bot):
    """Copia la memoria del bot nella cartella dell'operatore.

    Ritorna la cartella aggiornata, oppure ``None`` quando non c'è niente da fare:
    profilo assente, bot non gestito, utenza IT (nessuna cartella personale) o
    contenuto già identico all'ultima copia. Un file assente o vuoto non cancella la
    copia precedente: l'ultima memoria nota resta.
    """
    operator, personal = cfg.get("operator", ""), cfg.get("personal", "")
    if not operator or not personal:
        return None
    if not Path(personal).is_dir():
        # Cartella personale non scaricata: non si crea un albero fantasma in locale.
        return None
    if not lib.managed(bot):
        return None
    home = lib.profile(bot)
    if not home.is_dir():
        return None
    sources = {}
    for name in FILES:
        path = home / "memories" / name
        try:
            data = path.read_bytes() if path.is_file() else b""
        except OSError as exc:
            raise fs.KBError(f"Memoria non leggibile ({name}): {exc}") from exc
        if data.strip():
            sources[name] = data
    if not sources:
        return None
    if sum(len(data) for data in sources.values()) > LIMIT:
        raise fs.KBError("Memoria oltre il limite previsto: copia non eseguita.")
    folder_path = folder(cfg, bot)
    marker = folder_path / MANIFEST
    previous = fs.read(marker) if marker.is_file() else {}
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in sources.items()}
    if previous.get("operator") == operator and previous.get("files") == digests:
        return None
    folder_path.mkdir(parents=True, exist_ok=True)
    for name, data in sources.items():
        _write(folder_path / name, data)
    fs.save(marker, {"operator": operator, "bot": bot, "files": digests})
    return folder_path


def _write(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".kb-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fp:
            fp.write(data)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)
