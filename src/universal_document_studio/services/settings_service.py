"""Persisted user settings (non-sensitive).

Settings are stored as JSON in the per-user data directory. Never store
passwords, document contents, or secrets here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import MAX_RECENT_FILES, ensure_user_dirs, settings_path
from ..services.logging_service import get_logger

log = get_logger(__name__)

DEFAULT_SETTINGS: dict[str, Any] = {
    "recent_projects": [],
    "recent_exports_dir": "",
    "default_dpi": 300,
    "default_quality": "Balanced",
    "default_ocr_language": "eng",
    "default_bookmarks": True,
    "default_compress": True,
    "default_page_numbers": False,
    "theme": "system",
}


def load_settings() -> dict[str, Any]:
    path = settings_path()
    data = dict(DEFAULT_SETTINGS)
    try:
        if path.exists():
            with path.open("r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k in DEFAULT_SETTINGS:
                    if k in loaded:
                        data[k] = loaded[k]
    except Exception as exc:
        log.warning("Could not load settings from %s: %s", path, exc)
    # sanitize
    data["recent_projects"] = _sanitize_recent(data.get("recent_projects"))
    return data


def save_settings(settings: dict[str, Any]) -> None:
    path = settings_path()
    try:
        ensure_user_dirs()
        to_save = dict(DEFAULT_SETTINGS)
        for k in DEFAULT_SETTINGS:
            if k in settings:
                to_save[k] = settings[k]
        to_save["recent_projects"] = _sanitize_recent(to_save.get("recent_projects"))
        # Atomic write
        tmp = path.with_name(path.name + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(to_save, f, ensure_ascii=False, indent=2)
            f.write("\n")
        tmp.replace(path)
    except Exception as exc:
        log.warning("Could not save settings to %s: %s", path, exc)


def add_recent_project(settings: dict[str, Any], project_path: str) -> dict[str, Any]:
    recent = _sanitize_recent(settings.get("recent_projects"))
    if project_path in recent:
        recent.remove(project_path)
    recent.insert(0, project_path)
    settings["recent_projects"] = recent[:MAX_RECENT_FILES]
    return settings


def _sanitize_recent(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
    # dedupe preserving order
    seen = set()
    out = []
    for item in result:
        if item.lower() in seen:
            continue
        seen.add(item.lower())
        out.append(item)
    return out[:MAX_RECENT_FILES]
