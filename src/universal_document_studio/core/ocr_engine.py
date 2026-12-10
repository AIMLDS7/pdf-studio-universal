"""OCR and searchable-PDF helpers.

External tools (Tesseract, OCRmyPDF) are optional. All functions raise
clear RuntimeError messages when a required tool is missing.

The searchable-text overlay uses reportlab + pypdf (permissive licenses).
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from ..config import OCRMYPDF_TIMEOUT_SECONDS, OCR_CONFIDENCE_THRESHOLD
from ..services.logging_service import get_logger

log = get_logger(__name__)


def find_tesseract() -> Optional[str]:
    """Return path to tesseract executable, or None."""
    found = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Tesseract-OCR" / "tesseract.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
    return None


def find_ocrmypdf() -> Optional[str]:
    """Return path to ocrmypdf executable, or None."""
    found = shutil.which("ocrmypdf") or shutil.which("ocrmypdf.exe")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "uv" / "bin" / "ocrmypdf.exe",
            Path.home() / ".local" / "bin" / "ocrmypdf.exe",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
    return None


def tesseract_version() -> Optional[str]:
    """Return tesseract version string, or None if unavailable."""
    exe = find_tesseract()
    if not exe:
        return None
    try:
        result = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15)
        output = (result.stdout or result.stderr or "").strip()
        return output.splitlines()[0] if output else None
    except Exception as exc:
        log.debug("Could not read tesseract version: %s", exc)
        return None


def configure_pytesseract() -> None:
    """Point pytesseract at the discovered binary if needed."""
    try:
        import pytesseract
    except ImportError:
        return
    exe = find_tesseract()
    if exe:
        current = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
        if not shutil.which(str(current)) and os.path.isfile(exe):
            pytesseract.pytesseract.tesseract_cmd = exe


def ocr_image_to_text(image, language: str = "eng") -> str:
    """Run Tesseract OCR on a PIL image and return extracted text."""
    configure_pytesseract()
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(
            "pytesseract is not installed. Install the Python requirements to enable OCR."
        ) from exc
    if not find_tesseract():
        raise RuntimeError(
            "Tesseract OCR was not found. Install Tesseract and add it to PATH to enable OCR."
        )
    try:
        return pytesseract.image_to_string(image.convert("RGB"), lang=language)
    except Exception as exc:
        msg = str(exc)
        if "TesseractNotFoundError" in type(exc).__name__ or "not installed" in msg.lower():
            raise RuntimeError("Tesseract OCR was not found. Install Tesseract and add it to PATH.") from exc
        if "Error opening data file" in msg or "Failed loading language" in msg:
            raise RuntimeError(
                f"Tesseract language data for '{language}' was not found. "
                f"Install the requested language traineddata (for example 'eng' or 'deu')."
            ) from exc
        raise RuntimeError(f"OCR failed: {msg}") from exc


def ocr_image_to_word_items(image, language: str = "eng", confidence_threshold: int = OCR_CONFIDENCE_THRESHOLD) -> list[dict]:
    """Return OCR word boxes as dicts: left, top, width, height, text, conf."""
    configure_pytesseract()
    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as exc:
        raise RuntimeError("pytesseract is not installed. Install requirements to enable searchable PDFs.") from exc
    if not find_tesseract():
        raise RuntimeError("Tesseract OCR was not found. Install Tesseract and add it to PATH.")

    try:
        data = pytesseract.image_to_data(image.convert("RGB"), lang=language, output_type=Output.DICT, config="--psm 3")
    except Exception as exc:
        msg = str(exc)
        if "Error opening data file" in msg or "Failed loading language" in msg:
            raise RuntimeError(
                f"Tesseract language data for '{language}' was not found. "
                f"Install the requested language traineddata."
            ) from exc
        raise

    items = []
    texts = data.get("text", [])
    for i, raw_text in enumerate(texts):
        word = (raw_text or "").strip()
        if not word:
            continue
        try:
            conf = float(data.get("conf", ["-1"])[i])
        except Exception:
            conf = -1
        if conf < confidence_threshold:
            continue
        try:
            left = float(data["left"][i])
            top = float(data["top"][i])
            width = float(data["width"][i])
            height = float(data["height"][i])
        except Exception:
            continue
        items.append({"text": word, "left": left, "top": top, "width": width, "height": height, "conf": conf})
    return items


def build_invisible_text_overlay_pdf(
    page_width: float,
    page_height: float,
    items: list[dict],
) -> bytes:
    """Create a one-page PDF with invisible text items.

    Each item: x, y (PDF bottom-left baseline coords), text, fontsize.
    """
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_width, page_height))
    try:
        c.setTextRenderMode(3)  # invisible
    except Exception:
        pass
    for item in items:
        text = item.get("text", "")
        if not text:
            continue
        x = float(item["x"])
        y = float(item["y"])
        fontsize = float(item.get("fontsize", 10))
        try:
            c.setFont("Helvetica", fontsize)
        except Exception:
            pass
        try:
            c.drawString(x, y, text)
        except Exception:
            try:
                safe = text.encode("latin-1", errors="replace").decode("latin-1")
                c.drawString(x, y, safe)
            except Exception:
                continue
    c.showPage()
    c.save()
    return buf.getvalue()


def run_ocrmypdf(
    source: Path,
    target: Path,
    *,
    language: str = "eng",
    pdfa: bool = False,
    timeout: int = OCRMYPDF_TIMEOUT_SECONDS,
) -> None:
    """Run OCRmyPDF on source PDF and write to target atomically."""
    executable = find_ocrmypdf()
    if not executable:
        raise RuntimeError(
            "OCRmyPDF was not found. Install OCRmyPDF and Tesseract to create PDF/A or OCR output. "
            "See the README for Windows installation instructions."
        )
    if not find_tesseract():
        raise RuntimeError(
            "Tesseract OCR was not found. OCRmyPDF requires Tesseract. Install Tesseract and add it to PATH."
        )

    target = Path(target)
    source = Path(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_target = target.with_name(target.stem + ".ocr_tmp" + target.suffix)
    try:
        if temp_target.exists():
            temp_target.unlink()
        command = [
            executable,
            "--skip-text",
            "--deskew",
            "--rotate-pages",
            "--optimize", "1",
            "-l", language,
            "--output-type", "pdfa-2" if pdfa else "pdf",
            str(source),
            str(temp_target),
        ]
        log.info("Running OCRmyPDF (pdfa=%s, lang=%s) on %s", pdfa, language, source.name)
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0 or not temp_target.exists():
            detail = (result.stderr or result.stdout or "OCRmyPDF returned no details.").strip()
            if len(detail) > 4000:
                detail = detail[:1500] + "\n...[truncated]...\n" + detail[-2000:]
            raise RuntimeError(f"OCR/PDF-A conversion failed.\n{detail}")
        os.replace(temp_target, target)
    finally:
        if temp_target.exists():
            try:
                temp_target.unlink()
            except OSError:
                pass
