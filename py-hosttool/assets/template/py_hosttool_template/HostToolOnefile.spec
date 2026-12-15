# -*- mode: python ; coding: utf-8 -*-
"""Controlled Windows onefile build for {{APP_NAME}}.

onefile 会解包到临时目录，启动更慢且更容易被杀软拦截；只在 onedir 与
isolated smoke 都通过后使用。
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
    a.binaries,
    a.datas,
    [],
    name="{{EXE_NAME}}",
    console=False,
    upx=False,
    runtime_tmpdir=None,
)
