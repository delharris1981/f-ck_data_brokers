# -*- mode: python ; coding: utf-8 -*-
# PyInstaller one-folder build for the desktop window. Run with scripts/build_app.sh.

import os

ROOT = os.path.abspath(os.path.dirname(SPEC))
SOURCE = os.path.join(ROOT, 'src')
PACKAGE = os.path.join(SOURCE, 'fuck_data_brokers')

a = Analysis(
    [os.path.join(ROOT, 'scripts', 'gui_launcher.py')],
    pathex=[SOURCE],
    binaries=[],
    datas=[(os.path.join(PACKAGE, 'data'), 'fuck_data_brokers/data')],
    hiddenimports=['tkinter.ttk', 'tkinter.scrolledtext', 'tkinter.messagebox', 'tkinter.filedialog', 'tkinter.simpledialog'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Fuck Data Brokers',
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
    name='Fuck Data Brokers',
)

app = BUNDLE(
    coll,
    name='Fuck Data Brokers.app',
    icon=os.path.join(ROOT, 'assets', 'app.icns'),
    bundle_identifier=None,
)
