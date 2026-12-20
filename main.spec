# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build specification for Da Goose Companion v1.0.0.

Build from the repository root with::

    pyinstaller --noconfirm main.spec

Output: ``dist/DaGooseCompanion.exe`` (windowed single-file executable).
"""

from pathlib import Path

ROOT = Path(SPECPATH)

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[
        (str(ROOT / "da_goose" / "data" / "scold_quips.json"), "da_goose/data"),
        (str(ROOT / "assets" / "sounds" / "default"), "assets/sounds/default"),
        (str(ROOT / "assets" / "da_goose.ico"), "assets"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "scipy", "pandas", "IPython"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="DaGooseCompanion",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "assets" / "da_goose.ico"),
    version=str(ROOT / "assets" / "version_info.txt"),
)
