# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

project = Path(SPECPATH).resolve()
workspace = project.parents[1]

a = Analysis(
    [str(project / 'tournament_server.py')],
    pathex=[str(workspace)],
    binaries=[],
    datas=[(str(project / 'tournament_web'), 'tournament_web')] + collect_data_files('docx'),
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='TURNO — Секретариат',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(workspace / 'projects/server/tournament_web/static/secretariat.ico')],
)
