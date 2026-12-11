"""Backward-compatible launcher for Universal Document Studio.

The canonical source lives in the `src/universal_document_studio/` package.
This shim keeps `python universal_document_studio.py` working.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure src/ is importable when running from the project root.
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from universal_document_studio.main import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
