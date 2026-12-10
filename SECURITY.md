# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 3.1.x (current development line) | Yes (security fixes) |
| 3.0.x | Best effort only |
| < 3.0 | No |

## Reporting a vulnerability

Please do **not** open a public issue for a suspected security vulnerability.

Report vulnerabilities privately to the project maintainer via the support contact
published in the Microsoft Store listing or repository security contact.

Include:
- affected version
- Windows version / architecture
- reproduction steps or proof of concept
- impact assessment (data exposure, RCE, file overwrite, etc.)
- whether the issue involves a malicious document/sample (attach only if safe)

We will acknowledge receipt, investigate, and publish a fix or mitigation as
appropriate. Do not test against other users' data.

## Security design principles

- **Local-first processing.** Documents are processed locally. No automatic document upload.
- **No secret persistence.** PDF passwords and export passwords are never written to project files, logs, or crash reports.
- **Non-destructive source handling.** Original source files are never modified.
- **Safe subprocess usage.** External tools (LibreOffice, Tesseract, OCRmyPDF) are invoked with argument lists (no shell interpolation of user paths).
- **Atomic writes.** Project/export files are written to temp files and replaced atomically where possible.
- **Redaction is pixel burn-in.** Redacted export paths rasterize the affected page so original PDF text/vector objects are not copied into the redacted output. Users must still review exports.
- **Temp cleanup.** Session temp files are created in a dedicated temp directory and cleaned on exit.

## Known security limitations (must be disclosed)

- Redaction is rectangular and page-local. It does not remove duplicate sensitive content elsewhere in the document, metadata, comments, bookmarks, or other files.
- PDF/A and searchable PDF workflows rely on external tools; their security depends on the installed versions.
- Malformed PDFs/images can trigger parser vulnerabilities in third-party libraries. Keep dependencies patched.
- The app can open password-protected PDFs when the user provides the password; the password is held in memory only for the session.
- Office import uses local LibreOffice conversion; malformed office files are parsed by LibreOffice.
- The current project file stores absolute source paths for original user files (by design). Project files should be treated as sensitive if paths are sensitive.

## Dependency security

- Pin/lock dependencies for releases.
- Scan release builds with `pip-audit` (or equivalent).
- Update PyMuPDF, Pillow, OpenCV, PySide6, and Qt when security advisories are published.
- Generate SBOM for every release.
