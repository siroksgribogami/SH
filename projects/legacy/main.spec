# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project = Path(SPECPATH).resolve()
workspace = project.parents[1]

a = Analysis(
    [str(project / 'main.py')],
    pathex=[str(workspace)],
    binaries=[],
    datas=[
        (str(project / 'ui' / 'styles.qss'), 'ui'),
        (str(project / 'fonts' / 'DejaVuSansCondensed.ttf'), 'fonts'),
        (str(project / 'fonts' / 'DejaVuSansCondensed-Bold.ttf'), 'fonts'),
    ],
    hiddenimports=['openpyxl', 'xlrd'],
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
    name='MVPSportV2',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(workspace / 'assets' / 'ico.ico')],
)
