"""Copy the license files of every installed Python distribution into the build.

Run from the build environment after PyInstaller:
    python scripts/collect_licenses.py dist/UniversalDocumentStudio/licenses

This keeps the LGPL texts for PySide6/Qt and the other third-party licenses inside
the shipped package, next to THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

PATTERN = re.compile(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", re.IGNORECASE)
SKIP = {"pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib",
        "pytest", "pluggy", "iniconfig", "pip-audit", "pip-licenses", "altgraph", "pefile"}


def main(out_dir: str) -> int:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for dist in metadata.distributions():
        name = (dist.metadata.get("Name") or "").strip()
        if not name or name.lower() in SKIP:
            continue
        target = out / f"{name}-{dist.version}"
        for f in dist.files or []:
            if PATTERN.search(f.name) or PATTERN.search(str(f.parent)):
                src = Path(dist.locate_file(f))
                if src.is_file() and src.stat().st_size < 2_000_000:
                    target.mkdir(parents=True, exist_ok=True)
                    dest = target / src.name
                    if dest.exists():
                        dest = target / f"{src.parent.name}-{src.name}"
                    shutil.copy2(src, dest)
                    count += 1
        lic = dist.metadata.get("License")
        if lic and len(lic) < 200 and not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            (target / "LICENSE-from-metadata.txt").write_text(lic, encoding="utf-8")
            count += 1
    print(f"Collected {count} license files into {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "dist/UniversalDocumentStudio/licenses"))
