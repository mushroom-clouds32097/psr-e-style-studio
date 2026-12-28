# -*- mode: python ; coding: utf-8 -*-
import sys

IS_WIN = sys.platform == 'win32'

a = Analysis(
    ['run_studio.py'],
    pathex=['src'],
    binaries=[],
    datas=[('data/voices_gm_psre.json', 'data'), ('assets/app_icon.ico', 'assets'), ('assets/app_icon.png', 'assets')],
    hiddenimports=['rtmidi'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets', 'PySide6.Qt3DCore', 'PySide6.QtQml', 'PySide6.QtQuick'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PSR-E Style Studio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=IS_WIN,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/app_icon.ico'] if IS_WIN else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=IS_WIN,
    upx_exclude=[],
    name='PSR-E Style Studio',
)
