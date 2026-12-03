# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: pyinstaller --noconfirm MarcusRedact.spec  ->  dist/DocRedact/
# Built automatically on Windows by .github/workflows/release.yml (DocRedact installer for friends).
import ast
import os
import sys

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(SPECPATH)  # noqa: F821 (defined by PyInstaller)
ENGINE = os.path.join(ROOT, 'backend', 'engine')


def engine_imports():
    """Engine scripts run from data files via '--engine-exec' (runpy), so PyInstaller
    never sees their imports. Collect every top-level module they import, except
    sibling scripts (they are shipped as files and found through sys.path)."""
    local = set()
    for dp, _, fns in os.walk(ENGINE):
        local.update(os.path.splitext(f)[0] for f in fns if f.endswith('.py'))
    mods = set()
    for dp, _, fns in os.walk(ENGINE):
        for fn in fns:
            if not fn.endswith('.py'):
                continue
            with open(os.path.join(dp, fn), encoding='utf-8') as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    names = [node.module]
                else:
                    continue
                for n in names:
                    if n.split('.')[0] not in local:
                        mods.add(n)
    return sorted(mods)


datas = [('web', 'web'), ('backend/engine', 'backend/engine'), ('VERSION', '.'),
         ('icon.ico', '.')]
binaries = []
hiddenimports = ['numpy', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'pytesseract',
                 'cryptography', 'clr', 'backend.updater', 'backend.core'] + engine_imports()
for pkg in ('cv2', 'fitz', 'pymupdf', 'webview'):
    try:
        tmp_ret = collect_all(pkg)
    except Exception:  # noqa: BLE001  (pymupdf may not exist as a separate package)
        continue
    datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['app.py'],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'pytest'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='DocRedact',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,          # UPX-packed DLLs trigger antivirus false positives
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='DocRedact',
)
