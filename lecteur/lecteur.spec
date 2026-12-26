# -*- mode: python ; coding: utf-8 -*-
# Construction : ..\.venv\Scripts\python.exe -m PyInstaller lecteur.spec --noconfirm --distpath ..\dist --workpath ..\build
# Mode dossier, sans console. Moteur libVLC : a embarquer ensuite avec toolsembarquer_vlc.py (sinon, VLC installe).
import os
import imageio_ffmpeg

HERE = os.path.abspath(SPECPATH)
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

# modules Qt inutiles a l'appli (WebEngine, 3D, graphiques...) : retires pour alleger le dossier
QML_DROP = ("Qt3D", "QtQuick3D", "QtWebEngine", "QtWebView", "QtWebChannel", "QtCharts", "QtGraphs",
            "QtGraphs2D", "QtDataVisualization", "QtLocation", "QtPositioning", "QtSensors", "QtScxml",
            "QtTest", "QtRemoteObjects", "QtTextToSpeech", "QtWebSockets", "Qt5Compat",
            "QtQuick/VirtualKeyboard", "QtQuick/Scene3D", "QtQuick/Scene2D", "QtQuick/Pdf",
            "QtQuick/Timeline", "QtQuick/Particles")
DLL_DROP = ("Qt6WebEngine", "Qt63D", "Qt6Quick3D", "Qt6Charts", "Qt6Graphs", "Qt6DataVisualization", "Qt6Pdf",
            "Qt6Location", "Qt6Positioning", "Qt6Designer", "Qt6Sensors", "Qt6Bluetooth", "Qt6Nfc",
            "Qt6SerialPort", "Qt6VirtualKeyboard", "Qt6Scxml", "Qt6Test", "Qt6TextToSpeech", "Qt6WebView",
            "Qt6WebChannel", "Qt6RemoteObjects", "Qt6SpatialAudio", "Qt6Help", "Qt6Sql", "Qt6WebSockets",
            "Qt6QuickParticles", "Qt6QuickTimeline", "Qt6Core5Compat", "Qt6HttpServer", "Qt6Protobuf", "Qt6Grpc",
            "Qt6UiTools", "Qt6Svg", "Qt6Concurrent", "opengl32sw", "QtWebEngineProcess")
DLL_KEEP = ("Qt6SvgWidgets",)
# (Qt6Svg est necessaire au rendu des icones SVG : on le garde explicitement ci-dessous)


def keep(dest):
    d = dest.replace("\\", "/")
    if "imageio_ffmpeg/binaries" in d:              # deja copie dans ffmpeg/ : pas de doublon de 100 Mo
        return False
    for q in QML_DROP:
        if f"PySide6/qml/{q}/" in d or d.endswith(f"PySide6/qml/{q}"):
            return False
    base = os.path.basename(d)
    if base.startswith("Qt6Svg"):
        return True
    for x in DLL_DROP:
        if base.startswith(x):
            return False
    return True


a = Analysis(
    ["lecteur.py"],
    pathex=[HERE],
    binaries=[(FFMPEG, "ffmpeg")],
    datas=[("qml", "qml"), ("assets", "assets")],
    hiddenimports=["lecteur_app._tmdb_cle", "pycaw", "pycaw.pycaw", "comtypes", "comtypes.client", "PySide6.QtMultimedia", "PySide6.QtNetwork", "PySide6.QtQuick", "PySide6.QtQml",
                   "PySide6.QtSvg"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
              "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtWidgets",
              "PySide6.QtPdf", "PySide6.QtDesigner", "PIL"],
    # numpy : reperage du texte incruste dans l'image (incrustes.py), calcul sur la bande basse de chaque image
    noarchive=False,
)
a.binaries = [b for b in a.binaries if keep(b[0])]
a.datas = [d for d in a.datas if keep(d[0])]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Lecteur",
    icon=os.path.join(HERE, "assets", "lecteur.ico"),
    console=False,
    upx=False,
    version=os.path.join(HERE, "version.txt"),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Lecteur")
