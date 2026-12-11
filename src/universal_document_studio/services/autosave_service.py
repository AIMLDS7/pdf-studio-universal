"""Autosave / crash-recovery helpers.

Stores a recovery copy of the current project in the per-user data directory.
Recovery files never contain passwords. They are removed after a clean save/close.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from ..config import ensure_user_dirs, user_data_dir
from .logging_service import get_logger

log = get_logger(__name__)


def recovery_dir() -> Path:
    return user_data_dir() / "recovery"


def recovery_project_path() -> Path:
    return recovery_dir() / "recovery.udsproj"


def recovery_meta_path() -> Path:
    return recovery_dir() / "recovery.json"


def has_recovery() -> bool:
    return recovery_project_path().exists()


def write_recovery(payload: dict[str, Any], *, original_project_path: Optional[str] = None) -> Path:
    ensure_user_dirs()
    rdir = recovery_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    project_path = recovery_project_path()
    meta_path = recovery_meta_path()
    tmp = project_path.with_suffix(".udsproj.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(project_path)
    meta = {"original_project_path": original_project_path or "", "recovery_project_path": str(project_path)}
    tmp_meta = meta_path.with_suffix(".json.tmp")
    with tmp_meta.open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp_meta.replace(meta_path)
    log.debug("Recovery snapshot written: %s", project_path)
    return project_path


def read_recovery_meta() -> dict[str, Any]:
    path = recovery_meta_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def clear_recovery() -> None:
    for p in (recovery_project_path(), recovery_meta_path()):
        try:
            if p.exists():
                p.unlink()
        except Exception as exc:
            log.warning("Could not remove recovery file %s: %s", p, exc)
