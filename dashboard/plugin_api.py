"""Dashboard routes; only Desktop can commit the explicit review action."""

import asyncio
import importlib
import importlib.util
import sys
from pathlib import Path
from hashlib import sha256

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StrictBool

# Hermes imports the dashboard file as a standalone module, not a package.
directory = Path(__file__).resolve().parents[1] / "knowledge"
MODULE = "_hermes_kb_dashboard_" + sha256(str(directory).encode()).hexdigest()[:12]
if MODULE not in sys.modules:
    spec = importlib.util.spec_from_file_location(MODULE, directory / "__init__.py", submodule_search_locations=[str(directory)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module
    spec.loader.exec_module(module)

library = importlib.import_module(f"{MODULE}.library")
revisions = importlib.import_module(f"{MODULE}.revisions")

router = APIRouter()


class Connection(BaseModel):
    roots: list[str]
    personal: str = ""
    archive: str = ""
    operators: str = ""


class Proposal(BaseModel):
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
    task = getattr(router, "kb_check", None)
    result = call(library.state)
    if task and task.done() and not task.cancelled() and task.exception():
        result["error"] = str(task.exception())
    return {**result, "checking": bool(task and not task.done())}


@router.post("/connect")
def connect(body: Connection):
    return call(library.connect, paths=body.roots, personal=body.personal, archive=body.archive, operators=body.operators)


@router.post("/check")
async def check():
    # The secondary profile host has a bounded HTTP request lifetime.
    background = getattr(router, "kb_check", None)
    if background and not background.done():
        return {**call(library.state), "checking": True}
    if not library.connection():
        raise HTTPException(400, detail="Collega prima le cartelle della KB.")
    router.kb_check = asyncio.create_task(asyncio.to_thread(library.reconcile))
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
