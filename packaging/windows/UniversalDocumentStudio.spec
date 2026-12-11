# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Universal Document Studio.
# Run from repository root:
#   pyinstaller packaging/windows/UniversalDocumentStudio.spec

from pathlib import Path

root = Path(SPECPATH).resolve().parents[1]
src = root / 'src'

a = Analysis(
    [str(root / 'run_studio.py')],
    pathex=[str(src)],
    binaries=[],
    datas=[
        (str(root / 'README.md'), '.'),
        (str(root / 'LICENSE'), '.'),
        (str(root / 'THIRD_PARTY_NOTICES.md'), '.'),
        (str(root / 'docs' / 'privacy_policy.md'), 'docs'),
        (str(root / 'docs' / 'privacy_policy.html'), 'docs'),
    ],
    hiddenimports=[
        'pytesseract',
        'reportlab',
        'docx',
        'pypdf',
        'pypdfium2',
        'cryptography',
        'PIL',
        'cv2',
        'numpy',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyMuPDF', 'fitz', 'tkinter', 'matplotlib', 'scipy', 'pandas'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='UniversalDocumentStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='UniversalDocumentStudio',
)
