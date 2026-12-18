"""Native Desktop KB setup, alignment and IT review."""

import asyncio
import importlib
import importlib.util
import sys
from hashlib import sha256
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StrictBool

# Hermes imports the dashboard file as a standalone module, not a package.
directory = Path(__file__).resolve().parents[1] / "knowledge"
MODULE = "_hermes_kb_dashboard_" + sha256(str(directory).encode()).hexdigest()[:12]
if MODULE not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        MODULE, directory / "__init__.py", submodule_search_locations=[str(directory)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module
    spec.loader.exec_module(module)

package = sys.modules[MODULE]
library = importlib.import_module(f"{MODULE}.library")
revisions = importlib.import_module(f"{MODULE}.revisions")


def require_local_owner(request: Request) -> None:
    if not package.in_requrv_one():
        raise HTTPException(404, detail="Plugin non disponibile.")
    principal = getattr(request.state, "native_http_principal", None)
    if not principal or Path(principal["profile_id"]).resolve() != library.root():
        raise HTTPException(
            403,
            detail="Apri la KB dal profilo principale di ReQurv One su questo computer.",
        )


router = APIRouter(dependencies=[Depends(require_local_owner)])
checks: dict[Path, asyncio.Task] = {}


def start_check(owner: Path) -> bool:
    """Run one alignment in the background; True while a check is in flight.

    Alignment is not a thing people should have to remember to press: choosing the folder and
    starting a session are the events that trigger it. A second call while one is running joins
    the running check instead of queueing another.
    """
    running = checks.get(owner)
    if running and not running.done():
        return True
    checks[owner] = asyncio.create_task(asyncio.to_thread(library.reconcile))
    return True


class KBFolder(BaseModel, frozen=True, extra="forbid"):
    path: str


class OperatorChoice(BaseModel, frozen=True, extra="forbid"):
    path: str
    operator: str


class Proposal(BaseModel, frozen=True):
    operator: str
    bot: str
    skill: str
    rev: str


class Decision(Proposal):
    expected_version: str
    digest: str
    official_digest: str
    publish_change: StrictBool = False


def call(fn, **args):
    try:
        return fn(**args)
    except library.FAILURES as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@router.get("/state")
def status():
    task = checks.get(library.root())
    result = call(library.state)
    if task and task.done() and not task.cancelled() and task.exception():
        result["error"] = str(task.exception())
    return {**result, "checking": bool(task and not task.done())}


@router.post("/validate")
def validate(body: KBFolder):
    try:
        return library.inspect_kb(body.path)
    except library.FAILURES as exc:
        return {
            "valid": False,
            "connection": {},
            "departments": [],
            "bots": [],
            "errors": [str(exc)],
            "warnings": [],
        }


@router.post("/connect")
async def connect(body: KBFolder):
    owner = library.root()
    try:
        result = await asyncio.to_thread(library.connect_kb, body.path)
    except library.FAILURES as exc:
        report = {"valid": False, "errors": str(exc).splitlines(), "warnings": []}
        return {**status(), "report": report}
    # Linking the folder IS the event: the bots are aligned without waiting for a button. If a
    # check was already running, this joins it rather than starting a second one.
    start_check(owner)
    return {**result, "checking": True}


@router.post("/apply")
async def apply_operator(body: OperatorChoice):
    owner = library.root()
    try:
        result = await asyncio.to_thread(library.apply_it_operator, body.path, body.operator)
    except library.FAILURES as exc:
        report = {"valid": False, "errors": str(exc).splitlines(), "warnings": []}
        return {**status(), "report": report}
    start_check(owner)
    return {**result, "checking": True, "mode": "operator"}


@router.post("/check")
async def check():
    # A release can take several CLI invocations; return before the Desktop HTTP deadline.
    owner = library.root()
    background = checks.get(owner)
    if background and not background.done():
        return {**call(library.state), "checking": True}
    if not library.connection():
        raise HTTPException(400, detail="Collega prima le cartelle della KB.")
    start_check(owner)
    return {**library.state(), "checking": True}


@router.get("/proposals")
def proposals():
    return call(revisions.proposals)


@router.post("/review")
def review(body: Proposal):
    return call(revisions.review, **body.model_dump())


@router.post("/close")
def close(body: Decision):
    return call(revisions.close, **body.model_dump())
