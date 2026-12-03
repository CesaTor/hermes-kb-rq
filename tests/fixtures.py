"""Seed two throwaway KB views and verify the folder contract."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo  # noqa: E402

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="hermes-kb-fixture-") as name:
        root = Path(name)
        it, operator = root / "KB", root / "KB_OPERATOR"
        it.mkdir()
        operator.mkdir()
        demo.seed(it, operator)
        demo.verify(it, operator)
