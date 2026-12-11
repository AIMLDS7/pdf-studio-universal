"""Module entry point: `python -m universal_document_studio.main`."""

from __future__ import annotations

from .application import run


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
