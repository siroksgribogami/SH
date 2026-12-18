# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project = Path(SPECPATH).resolve()
workspace = project.parents[1]

a = Analysis(
    [str(project / 'mat_desk.py')],
    pathex=[],
    binaries=[],
    datas=[(str(workspace / 'projects/server/tournament_web/static/scoreboard.ico'), '.'),
           (str(workspace / 'projects/server/tournament_web/static/turno.png'), '.'),
           (str(workspace / 'projects/server/tournament_web/static/turno.svg'), '.')],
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
    name='TURNO — Пульт',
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
    icon=[str(workspace / 'projects/server/tournament_web/static/scoreboard.ico')],
)
