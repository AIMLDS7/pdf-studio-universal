#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH=src
python -m py_compile run_studio.py
find src/universal_document_studio -name '*.py' -print0 | xargs -0 -I{} python -m py_compile {}
python -m pytest -q
python test_document_processing.py
python test_pdf_export.py
python test_project_persistence.py
echo "ALL TESTS PASSED"
