# -*- mode: python ; coding: utf-8 -*-
import os
import sys

hiddenimports = ['websocket']
SSL_DLLS = {'libcrypto-3-x64.dll', 'libssl-3-x64.dll'}

a = Analysis(
    ['../aliyun_dl.py'], pathex=[], binaries=[], datas=[], hiddenimports=hiddenimports,
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PySide6', 'shiboken6', 'browser_helper'], noarchive=False, optimize=2,
)
a.binaries = [
    (item[0], os.path.join(sys.base_prefix, 'DLLs', item[0]), item[2])
    if item[0] in SSL_DLLS else item
    for item in a.binaries
]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, exclude_binaries=False, name='YunPanXia-Lite',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True, console=False,
    disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
    codesign_identity=None, entitlements_file=None,
    icon=[os.path.abspath(os.path.join(SPECPATH, '..', 'assets', 'app.ico'))],
)
