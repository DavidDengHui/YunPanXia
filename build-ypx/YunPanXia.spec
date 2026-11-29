# -*- mode: python ; coding: utf-8 -*-
import os
import sys

hiddenimports = ['websocket', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtNetwork']

QT_DLLS = {
    'Qt6Core.dll', 'Qt6Gui.dll', 'Qt6Widgets.dll', 'Qt6Network.dll',
    'Qt6WebEngineCore.dll', 'Qt6WebEngineWidgets.dll', 'Qt6Qml.dll', 'Qt6QmlMeta.dll', 'Qt6QmlModels.dll',
    'Qt6QmlWorkerScript.dll', 'Qt6Quick.dll', 'Qt6OpenGL.dll',
    'Qt6Positioning.dll', 'Qt6WebChannel.dll', 'Qt6PrintSupport.dll', 'Qt6QuickWidgets.dll',
}
QT_MODULES = {
    'QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd', 'QtNetwork.pyd',
    'QtWebEngineCore.pyd', 'QtWebEngineWidgets.pyd', 'QtQml.pyd', 'QtQuick.pyd',
    'QtPositioning.pyd', 'QtWebChannel.pyd', 'QtPrintSupport.pyd', 'QtQuickWidgets.pyd',
}
QT_PLUGINS = {'platforms/qwindows.dll', 'styles/qmodernwindowsstyle.dll',
              'tls/qcertonlybackend.dll', 'tls/qschannelbackend.dll',
              'tls/qopensslbackend.dll', 'imageformats/qico.dll',
              'imageformats/qjpeg.dll', 'imageformats/qgif.dll',
              'imageformats/qwebp.dll'}
QT_LOCALES = {'en-US.pak', 'zh-CN.pak'}
SSL_DLLS = {'libcrypto-3-x64.dll', 'libssl-3-x64.dll'}


def keep_binary(item):
    name = item[0].replace('\\', '/')
    if os.path.basename(name) == 'opengl32sw.dll':
        return False
    if name.startswith('PySide6/qml/'):
        return False
    if name.startswith('PySide6/plugins/'):
        return name[len('PySide6/plugins/'):] in QT_PLUGINS
    base = os.path.basename(name)
    if name.startswith('PySide6/') and base.startswith('Qt6') and base.endswith('.dll'):
        return base in QT_DLLS
    if name.startswith('PySide6/') and base.endswith('.pyd'):
        return base in QT_MODULES
    return True


def keep_data(item):
    name = item[0].replace('\\', '/')
    if name.startswith('PySide6/qml/'):
        return False
    if '/qtwebengine_locales/' in name:
        return os.path.basename(name) in QT_LOCALES
    if name.startswith('PySide6/translations/'):
        return False
    if name.startswith('PySide6/resources/'):
        base = os.path.basename(name)
        return '.debug.' not in base and not base.startswith('qtwebengine_devtools_resources')
    return True


a = Analysis(
    ['../aliyun_dl.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
a.binaries = [
    (item[0], os.path.join(sys.base_prefix, 'DLLs', item[0]), item[2])
    if item[0] in SSL_DLLS else item
    for item in a.binaries if keep_binary(item)
]
a.datas = [item for item in a.datas if keep_data(item)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='YunPanXia',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.abspath(os.path.join(SPECPATH, '..', 'assets', 'app.ico'))],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='YunPanXia',
    distpath='dist-small',
)
