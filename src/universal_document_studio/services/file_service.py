"""File and conversion helpers.

Handles LibreOffice discovery/conversion, text-to-PDF, and safe file operations.
No UI code here.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

from ..config import OFFICE_CONVERSION_TIMEOUT_SECONDS
from ..services.logging_service import get_logger

log = get_logger(__name__)


def find_libreoffice() -> Optional[str]:
    """Find a local LibreOffice executable (soffice/libreoffice)."""
    for executable in ("soffice", "libreoffice"):
        found = shutil.which(executable)
        if found:
            return found
    if os.name == "nt":
        roots = [
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA", ""),
        ]
        for root in roots:
            if not root:
                continue
            candidate = Path(root) / "LibreOffice" / "program" / "soffice.exe"
            if candidate.exists():
                return str(candidate)
    if sys.platform == "darwin":
        candidate = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
        if candidate.exists():
            return str(candidate)
    return None


def convert_office_file(source: Path, destination_dir: Path, libreoffice: str) -> Path:
    """Convert an Office file to PDF using an isolated LibreOffice profile.

    Uses a per-source unique output dir to avoid collisions. Never uses shell=True.
    """
    source = Path(source)
    destination_dir = Path(destination_dir)
    # Use a stable-ish unique dir name based on resolved path to avoid collisions.
    unique_dir = destination_dir / f"office_{abs(hash(str(source.resolve())))}_{os.getpid()}"
    unique_dir.mkdir(parents=True, exist_ok=True)
    profile = unique_dir / "profile"
    profile.mkdir(parents=True, exist_ok=True)
    command = [
        libreoffice,
        f"-env:UserInstallation={profile.as_uri()}",
        "--headless",
        "--nologo",
        "--nolockcheck",
        "--norestore",
        "--convert-to", "pdf",
        "--outdir", str(unique_dir),
        str(source),
    ]
    log.info("Converting Office file via LibreOffice: %s", source.name)
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=OFFICE_CONVERSION_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"LibreOffice conversion timed out for {source.name} after {OFFICE_CONVERSION_TIMEOUT_SECONDS}s."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Could not launch LibreOffice: {exc}") from exc

    converted = unique_dir / f"{source.stem}.pdf"
    if result.returncode != 0 or not converted.exists():
        # Try to find any PDF produced (some names differ slightly).
        pdfs = list(unique_dir.glob("*.pdf"))
        if result.returncode == 0 and len(pdfs) == 1:
            converted = pdfs[0]
        else:
            detail = (result.stderr or result.stdout or "LibreOffice returned no details.").strip()
            if len(detail) > 2000:
                detail = detail[:1000] + "\n...[truncated]...\n" + detail[-800:]
            raise RuntimeError(f"Could not convert {source.name} to PDF.\n{detail}")
    return converted


def text_file_to_pdf(source: Path, destination: Path) -> Path:
    """Create a plain, paginated PDF from a UTF-8/Windows text file."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas

    source = Path(source)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    try:
        text = source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = source.read_text(encoding="cp1252", errors="replace")

    page_w, page_h = A4
    margin, font_size, line_h = 42, 9, 12
    max_chars_per_line = 500
    pdf = canvas.Canvas(str(destination), pagesize=A4)
    pdf.setTitle(source.name)
    y = page_h - margin
    pdf.setFont("Courier", font_size)

    def new_page():
        nonlocal y
        pdf.showPage()
        pdf.setFont("Courier", font_size)
        y = page_h - margin

    for raw in (text.splitlines() or [""]):
        raw = raw.expandtabs(4)
        # Wrap long lines by width; also hard-break very long tokens.
        if not raw:
            wrapped = [""]
        else:
            wrapped = []
            current = ""
            for token in raw.split(" "):
                # Hard-break tokens that are wider than the page.
                while stringWidth(token, "Courier", font_size) > (page_w - 2 * margin) and len(token) > 1:
                    # Find split point
                    cut = max(1, len(token) // 2)
                    while cut < len(token) and stringWidth(token[:cut], "Courier", font_size) <= (page_w - 2 * margin):
                        cut += 1
                    cut = max(1, cut - 1)
                    piece = token[:cut]
                    if current:
                        wrapped.append(current)
                        current = ""
                    wrapped.append(piece)
                    token = token[cut:]
                candidate = token if not current else current + " " + token
                if stringWidth(candidate, "Courier", font_size) <= page_w - 2 * margin:
                    current = candidate
                else:
                    if current:
                        wrapped.append(current)
                    current = token
            if current:
                wrapped.append(current)
            if not wrapped:
                wrapped = [""]

        for value in wrapped:
            if y < margin:
                new_page()
            pdf.drawString(margin, y, value[:max_chars_per_line])
            y -= line_h

    pdf.save()
    return destination


def safe_unlink(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError as exc:
        log.warning("Could not remove temp file %s: %s", path, exc)


def atomic_write_text(target: Path, text: str, *, encoding: str = "utf-8") -> None:
    """Write text atomically via a temp file in the same directory."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + f".{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding=encoding, newline="\n") as f:
            f.write(text)
        os.replace(tmp, target)
    finally:
        safe_unlink(tmp)


def sanitize_filename(name: str, fallback: str = "page") -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_ ." else "_" for c in (name or "")).strip(" ._")
    return cleaned or fallback
