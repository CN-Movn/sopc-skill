# -*- mode: python ; coding: utf-8 -*-
"""Controlled Windows onedir build for {{APP_NAME}}.

只声明项目真实依赖；不要改成 collect_all("PySide6")，也不要盲目添加
hiddenimports。onedir 先通过 isolated smoke，再决定是否交付 onefile。
"""

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("hosttool/data", "hosttool/data")],
    hiddenimports=["serial.tools.list_ports"],
    hookspath=[],
    excludes=[],
)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="{{EXE_NAME}}",
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="{{EXE_NAME}}",
)
