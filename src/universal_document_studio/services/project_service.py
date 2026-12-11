"""Project persistence (.udsproj).

Project files store page order and non-destructive edit state. They never store
passwords or export secrets. Original source files are referenced by path;
generated conversion PDFs (from Office/TXT imports) are copied into a sidecar
assets folder next to the project file.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any, Optional

from ..config import APP_VERSION, PROJECT_EXTENSION, PROJECT_FORMAT, PROJECT_SCHEMA_VERSION
from ..core.page_model import DocumentPage
from ..services.logging_service import get_logger

log = get_logger(__name__)


class ProjectError(ValueError):
    """Invalid or unsupported project file."""


def project_assets_dir(project_path: Path) -> Path:
    return project_path.parent / f"{project_path.stem}_assets"


def is_managed_source(source: Path, *, session_temp_dir: Path, current_project_path: Optional[Path]) -> bool:
    """True if the source lives in a managed temp/assets location that must be copied."""
    source = source.resolve()
    managed_roots = [Path(session_temp_dir).resolve()]
    if current_project_path:
        managed_roots.append(project_assets_dir(current_project_path).resolve())
    for root in managed_roots:
        try:
            source.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def copy_managed_asset(source: Path, project_path: Path, assets_dir: Path) -> str:
    """Copy a managed/generated source into the project assets folder.

    Returns a project-relative path string.
    """
    source = Path(source).resolve()
    if not source.exists():
        raise FileNotFoundError(f"Managed source file is missing: {source}")
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    assets_dir.mkdir(parents=True, exist_ok=True)
    asset_name = f"{digest.hexdigest()[:20]}{source.suffix.lower()}"
    asset_path = assets_dir / asset_name
    if not asset_path.exists():
        shutil.copy2(source, asset_path)
    return os.path.relpath(asset_path, project_path.parent)


def resolve_source_reference(
    source: Path,
    *,
    project_path: Path,
    assets_dir: Path,
    session_temp_dir: Path,
    current_project_path: Optional[Path],
) -> str:
    """Return a durable source reference for a page source.

    - Original user files: stored as absolute path (documented limitation).
    - Generated/temp/previous-project-assets: copied into the project's assets dir
      and stored as a relative path.
    """
    source = Path(source)
    if not is_managed_source(source, session_temp_dir=session_temp_dir, current_project_path=current_project_path):
        return str(source.resolve())
    return copy_managed_asset(source.resolve(), project_path, assets_dir)


def build_project_payload(
    pages: list[DocumentPage],
    *,
    project_path: Path,
    session_temp_dir: Path,
    current_project_path: Optional[Path],
    selected_page_id: Optional[str] = None,
) -> dict[str, Any]:
    """Build a serializable project payload. Never includes passwords."""
    project_path = Path(project_path)
    assets_dir = project_assets_dir(project_path)
    records = []
    for page in pages:
        source_ref = resolve_source_reference(
            page.source_path,
            project_path=project_path,
            assets_dir=assets_dir,
            session_temp_dir=session_temp_dir,
            current_project_path=current_project_path,
        )
        records.append({
            "page_id": page.page_id,
            "source_path": source_ref,
            "kind": page.kind,
            "page_index": int(page.page_index),
            "label": page.label,
            "rotation": int(page.rotation) % 360,
            "crop_quad": [list(point) for point in page.crop_quad] if page.crop_quad else None,
            "crop_polygon": [list(point) for point in page.crop_polygon] if page.crop_polygon else None,
            "enhancements": dict(page.enhancements or {}),
            "curve_x": float(page.curve_x),
            "curve_y": float(page.curve_y),
            "redactions": [list(rect) for rect in page.redactions],
            # Intentionally do not serialize source_password or export passwords.
        })
    return {
        "project_format": PROJECT_FORMAT,
        "schema_version": PROJECT_SCHEMA_VERSION,
        "app_version": APP_VERSION,
        "selected_page_id": selected_page_id,
        "pages": records,
    }


def write_project_file(project_path: Path, payload: dict[str, Any]) -> None:
    """Atomically write a project JSON file."""
    project_path = Path(project_path)
    project_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = project_path.with_name(project_path.name + f".{os.getpid()}.partial")
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp, project_path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def read_project_file(project_path: Path) -> dict[str, Any]:
    """Read and validate basic project structure."""
    project_path = Path(project_path)
    with project_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ProjectError("Project file is not a JSON object.")
    if payload.get("project_format") != PROJECT_FORMAT:
        raise ProjectError("This file is not a Universal Document Studio project.")
    schema = payload.get("schema_version")
    if schema != PROJECT_SCHEMA_VERSION:
        raise ProjectError(f"Unsupported project schema version: {schema!r}")
    pages = payload.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ProjectError("The project does not contain any pages.")
    return payload


def resolve_project_source_path(raw_source: str, project_path: Path) -> Path:
    """Resolve a source path stored in the project file."""
    p = Path(raw_source)
    if p.is_absolute():
        return p
    return (project_path.parent / p).resolve()


def record_to_page(
    record: dict[str, Any],
    *,
    source_path: Path,
    source_password: Optional[str] = None,
) -> DocumentPage:
    """Convert a validated project record into a DocumentPage."""
    kind = record.get("kind")
    if kind not in {"pdf", "image"}:
        raise ProjectError(f"Unknown page source type: {kind!r}")
    page_index = int(record.get("page_index", 0))
    if page_index < 0:
        raise ProjectError(f"Invalid negative page index: {page_index}")

    quad = record.get("crop_quad")
    polygon = record.get("crop_polygon")
    redactions_raw = record.get("redactions", [])
    if not isinstance(redactions_raw, list):
        redactions_raw = []
    enhancements = record.get("enhancements") or {}
    if not isinstance(enhancements, dict):
        enhancements = {}

    def _point_list(value: Any, expected_len: Optional[int] = None) -> Optional[tuple]:
        if value is None:
            return None
        if not isinstance(value, list):
            return None
        if expected_len is not None and len(value) != expected_len:
            return None
        points = []
        for point in value:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                return None
            x, y = float(point[0]), float(point[1])
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                # Clamp defensively rather than rejecting the whole project.
                x = min(1.0, max(0.0, x))
                y = min(1.0, max(0.0, y))
            points.append((x, y))
        return tuple(points) if points else None

    def _rect_list(value: Any) -> list[tuple[float, float, float, float]]:
        rects = []
        for rect in value:
            if not isinstance(rect, (list, tuple)) or len(rect) != 4:
                continue
            try:
                vals = [float(v) for v in rect]
            except (TypeError, ValueError):
                continue
            # clamp
            vals = [min(1.0, max(0.0, v)) for v in vals]
            x0, y0, x1, y1 = vals
            if abs(x1 - x0) > 0.001 and abs(y1 - y0) > 0.001:
                rects.append((x0, y0, x1, y1))
        return rects

    page_id = str(record.get("page_id") or "").strip() or str(__import__("uuid").uuid4())
    return DocumentPage(
        source_path=Path(source_path),
        kind=kind,
        page_index=page_index,
        label=str(record.get("label") or Path(source_path).name),
        page_id=page_id,
        rotation=int(record.get("rotation", 0)) % 360,
        crop_quad=_point_list(quad, expected_len=4),
        crop_polygon=_point_list(polygon),
        enhancements=dict(enhancements),
        curve_x=float(record.get("curve_x", 0.0)),
        curve_y=float(record.get("curve_y", 0.0)),
        redactions=_rect_list(redactions_raw),
        source_password=source_password,
    )
