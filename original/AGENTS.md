# Maintainer and Coding-Agent Instructions

Before making changes, read `PERSONA.md` and `log.md`.

- Treat `PERSONA.md` as the project's engineering and product-quality contract.
- Treat `log.md` as the chronological source of truth for implemented work and verification status.
- Preserve the offline-first and non-destructive design.
- Do not claim a capability is complete unless it exists in the code and has a relevant test or a documented manual verification step.
- For every material change, update `log.md`, the README and any affected requirements/install scripts.
- Run syntax checks and the processing, PDF export and project-persistence smoke tests. For UI changes, explicitly state whether the GUI was launched and interacted with on Windows.
- Never replace the changelog with a summary. Append a new dated entry.
- Keep limitations visible, especially around OCR accuracy, PDF/A validation, text reconstruction, curvature correction and redaction review.
