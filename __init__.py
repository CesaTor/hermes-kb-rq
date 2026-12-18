"""Hermes entry point; the same service backs Desktop and the local CLI."""

import argparse
import json
import logging
import re
import threading
import time
from pathlib import Path

from hermes_cli.config import load_config_readonly

from .knowledge import files as fs
from .knowledge import in_requrv_one
from .knowledge import library as lib
from .knowledge import memory as mem
from .knowledge import revisions as rev

# One startup alignment at a time per process; reconcile() has its own cross-process lock.
_auto_check = threading.Lock()
STARTUP_FRESHNESS_HOURS = 6


def align_at_startup(freshness_hours=STARTUP_FRESHNESS_HOURS):
    """Align the bots in the background when the first session starts, at most once per window.

    Opening the app and starting to work is the event: nobody should have to press "controlla e
    allinea" to find yesterday's folders. reconcile() takes check.lock and skips bots with a turn
    open, so this never steps on a chat in progress. Returns the thread it started, or None.
    """
    try:
        if not lib.connection():
            return None
        marker = lib.data_dir() / "last.json"
        if marker.is_file() and time.time() - marker.stat().st_mtime < freshness_hours * 3600:
            return None
    except (lib.FAILURES, OSError):
        return None
    if not _auto_check.acquire(blocking=False):
        return None

    def run():
        try:
            lib.reconcile()
        except lib.FAILURES as exc:
            logging.getLogger(__name__).warning("Allineamento all'avvio non riuscito: %s", exc)
        finally:
            _auto_check.release()

    thread = threading.Thread(target=run, daemon=True, name="hermes-kb-startup-check")
    thread.start()
    return thread


def register(ctx):
    if not in_requrv_one():
        return
    held = {}

    def current():
        bot = ctx.profile_name
        if not bot or bot == "default":
            return bot, {}, {}
        try:
            fs.slug(bot)
        except fs.KBError:
            return None, {}, {}
        state = lib.managed(bot)
        if not state and not (lib.store(bot) / "install.json").is_file():
            return bot, {}, {}
        try:
            lib.check_profile(bot, state)
        except lib.FAILURES:
            return None, {}, {}
        return bot, state, lib.connection()

    def before_turn(session_id="", turn_id="", **_):
        bot, state, cfg = current()
        if not bot or bot == "default":
            return
        if not state and not (lib.store(bot) / "install.json").is_file():
            return
        if state and cfg.get("operator"):
            # A refused edit must not mask later releases.
            rev.clean_prepared(bot)
        message = lib.turn_block(bot)
        if message:
            return block(message)
        key = (session_id, turn_id)
        if key in held:
            return
        fd = fs.acquire(lib.store(bot) / "turn.lock")
        if fd is not None:
            # Contention is not an error: the lock only tells the alignment to wait.
            # Blocking here would refuse a second chat or a delegated child.
            held[key] = fd

    def end_turn(session_id="", turn_id="", **_):
        bot, state, cfg = current()
        # La memoria del bot si salva alla fine della sessione (più a ogni `kb check`):
        # è il momento in cui la revisione in background ha già scritto. Il lock delle
        # revisioni non c'entra, e un errore di archiviazione non deve mai far fallire
        # la chiusura.
        if bot and state and cfg.get("operator"):
            try:
                mem.save(cfg, bot)
            except lib.FAILURES as exc:
                logging.getLogger(__name__).warning("Memoria non salvata: %s", exc)
        pending = [
            key
            for key in held
            if key == (session_id, turn_id) or (not turn_id and key[0] == session_id)
        ]
        if not pending:
            return
        try:
            if state and cfg.get("operator") and not cfg_approval():
                rev.clean_prepared(bot)
        finally:
            for key in pending:
                held.pop(key).close()

    def cfg_approval():
        return (load_config_readonly().get("skills") or {}).get("write_approval", False)

    def block(message):
        return {"action": "block", "message": message}

    def guard(tool_name="", args=None, **_):
        args = args or {}
        bot, state, cfg = current()
        if not bot or bot == "default" or not state:
            return
        if (lib.store(bot) / "install.json").exists():
            return block("Allineamento in corso. Riprova dopo il controllo.")
        if tool_name in {"write_file", "patch", "file_edit", "terminal", "execute_code", "process_manage"}:
            protected = [lib.store(bot), lib.profile(bot) / "skills"]
            protected.extend(Path(p) for p in cfg.get("roots", []))
            protected.extend(
                Path(cfg[k]) for k in ("personal", "archive", "operators", "assignment") if cfg.get(k)
            )
            if tool_name in {"terminal", "execute_code", "process_manage"}:
                text = json.dumps(args, ensure_ascii=False)
                if any(str(path) and str(path) in text for path in protected):
                    return block("Le cartelle della KB e il profilo del bot non si modificano da qui.")
            raw = [args.get("path"), args.get("file_path")]
            patch = args.get("patch")
            if isinstance(patch, str):
                raw += re.findall(
                    r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$",
                    patch,
                    re.MULTILINE,
                )
            if any(
                Path(p).expanduser().resolve().is_relative_to(parent.resolve())
                for p in raw
                if isinstance(p, str) and p
                for parent in protected
            ):
                return block(
                    "Per modificare le skill aziendali usa skill_manage; i file della KB non si modificano da questo bot."
                )
        if tool_name != "skill_manage":
            return
        if not cfg.get("operator"):
            return block(
                "Per provare una modifica usa un’utenza operatore. L’IT pubblica dalla revisione."
            )
        operations = args.get("operations") or [args]
        if not isinstance(operations, list):
            return block("Operazioni skill non valide.")
        for op in operations:
            if not isinstance(op, dict):
                return block("Operazioni skill non valide.")
            name = op.get("name") or args.get("name")
            if not name:
                continue
            try:
                fs.slug(name)
            except fs.KBError:
                return block("Usa un nome skill semplice, senza categoria o percorso.")
            if op.get("category") or op.get("action") == "delete":
                return block(
                    "Usa skill senza categoria. Le skill non si eliminano dalla chat aziendale."
                )
            official = fs.child(lib.official(bot, state), name)
            if official.is_dir() and not rev.active(bot, name).is_dir():
                return block(
                    f"Prima di modificarla, chiama kb_prepare_skill con name={name!r}, poi ripeti con skill_manage."
                )

    def save_skill(name):
        bot, state, cfg = current()
        if not state or not cfg.get("operator") or not name:
            return
        try:
            with fs.lock(lib.store(bot) / "revision.lock"):
                rev.capture(cfg, bot, name, state)
        except lib.FAILURES as exc:
            # Keep the active copy. The next check rebuilds and delivers its snapshot.
            logging.getLogger(__name__).warning(
                "Revisione da riprovare al prossimo controllo: %s", exc
            )

    def lifecycle(action="", skill_name="", **_):
        if action in {"created", "patched", "edited"}:
            save_skill(skill_name)

    def after(tool_name="", args=None, status="", result=None, **_):
        if tool_name != "skill_manage" or status != "ok":
            return
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                return
        if (
            not isinstance(result, dict)
            or result.get("success") is not True
            or result.get("staged")
        ):
            return
        args = args or {}
        for op in args.get("operations") or [args]:
            if isinstance(op, dict):
                save_skill(op.get("name") or args.get("name"))

    lib.hybrid.register_reader(ctx, current)

    def prepare(args, **_):
        try:
            bot, state, cfg = current()
            if not state or not cfg.get("operator"):
                raise fs.KBError(
                    "Disponibile solo sui bot aziendali collegati a un operatore."
                )
            name = fs.slug(args.get("name"))
            with fs.lock(lib.store(bot) / "revision.lock"):
                rev.prepare(bot, name, state)
            return json.dumps(
                {
                    "ok": True,
                    "message": "Copia locale pronta. Ora usa skill_manage per la modifica.",
                }
            )
        except lib.FAILURES as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    _, managed_state, connection = current()
    if managed_state and connection.get("operator"):
        ctx.register_tool(
            name="kb_prepare_skill",
            toolset="hermes-kb",
            handler=prepare,
            description="Prepara la copia locale di una skill certificata prima di modificarla.",
            schema={
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        )
    for event, callback in (
        ("pre_tool_call", guard),
        ("post_tool_call", after),
        ("on_skill_lifecycle", lifecycle),
        ("pre_llm_call", before_turn),
        ("on_session_end", end_turn),
        ("on_session_start", lambda **_: align_at_startup()),
    ):
        ctx.register_hook(event, callback)
    ctx.register_cli_command(
        name="kb",
        help="Collega e controlla i bot aziendali",
        setup_fn=parser,
        handler_fn=cli,
    )


def parser(p):
    actions = p.add_subparsers(dest="action", required=True)
    trial = actions.add_parser("hybrid", help="Collega KB con biblioteche, profilo assegnato e deposito separati")
    trial.add_argument("--root", action="append", required=True)
    trial.add_argument("--assignment", required=True)
    trial.add_argument("--personal", required=True)
    for name in ("verify", "connect"):
        command = actions.add_parser(name)
        source = command.add_mutually_exclusive_group(required=True)
        source.add_argument(
            "--kb", help="Rileva automaticamente reparti e utenza dalla cartella KB"
        )
        source.add_argument("--root", action="append")
        account = command.add_mutually_exclusive_group()
        account.add_argument("--personal", default="")
        account.add_argument("--operators", default="")
        command.add_argument("--archive", default="")
    for name in ("check", "status", "proposals"):
        actions.add_parser(name)
    seal = actions.add_parser(
        "seal", help="Valida il bot pubblicato e ne scrive le impronte"
    )
    seal.add_argument("bot")
    seal.add_argument("--root", action="append")


def cli(args: argparse.Namespace):
    try:
        if args.action == "hybrid":
            print(json.dumps(lib.hybrid.connect(args.root, args.assignment, args.personal)))
            return 0
        connection_commands = {"connect": lib.connect, "verify": lib.inspect_connection}
        if command := connection_commands.get(args.action):
            if args.kb:
                if args.personal or args.archive or args.operators:
                    raise fs.KBError(
                        "Con --kb i percorsi sono rilevati automaticamente."
                    )
                value = {"connect": lib.connect_kb, "verify": lib.inspect_kb}[
                    args.action
                ](args.kb)
            else:
                value = command(args.root, args.personal, args.archive, args.operators)
        else:
            value = {
                "check": lib.reconcile,
                "status": lib.state,
                "proposals": rev.proposals,
                "seal": lambda: lib.seal(args.bot, args.root),
            }[args.action]()
        print(json.dumps(value, ensure_ascii=False, indent=2))
    except lib.FAILURES as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1
    return int(value.get("valid") is False)
