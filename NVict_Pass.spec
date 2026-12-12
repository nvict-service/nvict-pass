# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller-spec voor NVict Pass (one-folder build: snellere opstart)."""
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [
    ('favicon.ico', '.'),
    ('logo.png', '.'),
    ('legal/*.txt', 'legal'),
]
binaries = []
hiddenimports = ['version'] + collect_submodules('nvict_pass')

# Windows Hello (pywinrt): elk winrt-pakket heeft een eigen .pyd
for pkg in ('winrt',):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception:
        pass

# zxcvbn: woordenlijsten meenemen
d, b, h = collect_all('zxcvbn')
datas += d; binaries += b; hiddenimports += h

# pykeepass: lege database (sjabloon voor nieuwe databases)
d, b, h = collect_all('pykeepass')
datas += d; binaries += b; hiddenimports += h

# Nederlandse vertaling van Qt's standaardknoppen (Ja/Nee/Annuleren)
import PySide6
_qm = os.path.join(os.path.dirname(PySide6.__file__), 'translations', 'qtbase_nl.qm')
if os.path.exists(_qm):
    datas += [(_qm, 'PySide6/translations')]

excludes = ['tkinter', 'pandas', 'numpy', 'matplotlib', 'IPython', 'PIL', 'scipy',
            'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.Qt3DCore',
            'PySide6.QtMultimedia', 'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.QtCharts']

a = Analysis(
    ['NVict_Pass.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='NVict_Pass',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['favicon.ico'],
    version='version_info.txt',
)

# Browserkoppeling: klein consoleprogramma dat de browser start (native messaging, KeePassXC-Browser)
b = Analysis(
    ['NVict_Pass_Browser.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=collect_submodules('nacl'),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes + ['PySide6', 'shiboken6', 'pykeepass', 'lxml', 'argon2', 'zxcvbn', 'winrt'],
    noarchive=False,
    optimize=0,
)
pyz_b = PYZ(b.pure)
exe_b = EXE(
    pyz_b,
    b.scripts,
    [],
    exclude_binaries=True,
    name='NVict_Pass_Browser',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=['favicon.ico'],
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    exe_b,
    a.binaries,
    a.datas,
    b.binaries,
    b.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='NVict_Pass',
)
