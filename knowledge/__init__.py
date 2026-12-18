"""ReQurv One KB: release discovery, profile alignment, and operator history."""

import os
from pathlib import Path


def in_requrv_one() -> bool:
    # The Desktop build exports the same identity to its local gateway; a service restarted
    # outside the desktop carries it in the home marker written at startup.
    if os.environ.get("HERMES_DISTRIBUTION", "").strip().lower() == "reagent":  # health: allow HX002 -- product identity
        return True
    home = os.environ.get("HERMES_HOME", "").strip()
    if not home:
        return False
    try:
        return (Path(home) / "distribution").read_text(encoding="utf-8").strip().lower() == "reagent"
    except OSError:
        return False
