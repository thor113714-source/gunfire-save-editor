# Windows 单文件版。界面使用 Qt Widgets，资源格式为 PNG 和 ICO。
a = Analysis(
    ['gunfire_qt.py'],
    datas=[('catalog.json', '.'), ('使用说明.txt', '.'), ('ui_assets', 'ui_assets')],
    hiddenimports=['winreg'],
    excludes=['tkinter', 'PySide6.QtNetwork', 'PySide6.QtSvg',
              'PySide6.QtOpenGL', 'PySide6.QtQml', 'PySide6.QtQuick'],
)

def required(entry):
    name = entry[0].replace('\\', '/')
    if name.startswith('PySide6/plugins/'):
        return name in {
            'PySide6/plugins/platforms/qwindows.dll',
            'PySide6/plugins/imageformats/qico.dll',
            'PySide6/plugins/styles/qmodernwindowsstyle.dll',
        }
    if name.startswith('PySide6/translations/'):
        return name.endswith(('_zh_CN.qm', '_en.qm'))
    return name not in {'PySide6/opengl32sw.dll', 'PySide6/Qt6Network.dll',
                        'PySide6/Qt6Svg.dll'}

a.binaries = list(filter(required, a.binaries))
a.datas = list(filter(required, a.datas))
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, [],
          name='GunfireSaveEditor', console=False,
          icon=['ui_assets/editor.ico'], upx=False)
