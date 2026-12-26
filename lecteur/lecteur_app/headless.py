"""Rendu Qt Quick sur GPU (Direct3D 11) SANS fenetre : QQuickRenderControl + texture hors ecran (repris du spike).
Sert aux tests automatiques et aux captures (QT_QPA_PLATFORM=offscreen) : aucune fenetre n'existe a l'ecran.
Le backend 'software' de offscreen ne dessine pas VideoOutput, d'ou ce montage."""
from PySide6.QtCore import QCoreApplication, QEvent, QPointF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (QImage, QKeyEvent, QMouseEvent, QRhiColorAttachment, QRhiReadbackDescription,
                           QRhiReadbackResult, QRhiRenderBuffer, QRhiTexture, QRhiTextureRenderTargetDescription,
                           QWheelEvent, QFocusEvent)
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickRenderControl, QQuickRenderTarget, QQuickWindow, QSGRendererInterface


class HeadlessHost:
    def __init__(self, w=1440, h=810, dpr=1.0):
        QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Direct3D11)
        self.rc = QQuickRenderControl()
        self.win = QQuickWindow(self.rc)
        self.rc.initialize()
        self.rhi = self.rc.rhi()
        self.w, self.h, self.dpr = w, h, dpr
        self.renders = 0
        self.dirty = True
        self._make_target()
        self.win.setGeometry(0, 0, w, h)
        self.engine = QQmlEngine()
        self.root = None
        # En file d'attente, jamais en direct : sceneChanged part aussi PENDANT sync(), verrou de l'image tenu ; un
        # appel Python direct y attend le GIL, que le fil d'affichage de VLC tient en attendant ce verrou (blocage
        # total constate le 26/12 sur un fichier 4K HDR).
        self.rc.renderRequested.connect(self._mark, Qt.ConnectionType.QueuedConnection)
        self.rc.sceneChanged.connect(self._mark, Qt.ConnectionType.QueuedConnection)
        self.timer = QTimer()
        self.timer.setInterval(4)
        self.timer.timeout.connect(self.render)

    def _make_target(self):
        pw, ph = int(self.w * self.dpr), int(self.h * self.dpr)
        self.tex = self.rhi.newTexture(QRhiTexture.Format.RGBA8, QSize(pw, ph), 1,
                                       QRhiTexture.Flag.RenderTarget | QRhiTexture.Flag.UsedAsTransferSource)
        assert self.tex.create()
        self.ds = self.rhi.newRenderBuffer(QRhiRenderBuffer.Type.DepthStencil, QSize(pw, ph), 1)
        assert self.ds.create()
        desc = QRhiTextureRenderTargetDescription(QRhiColorAttachment(self.tex))
        desc.setDepthStencilBuffer(self.ds)
        self.rt = self.rhi.newTextureRenderTarget(desc)
        self.rpd = self.rt.newCompatibleRenderPassDescriptor()
        self.rt.setRenderPassDescriptor(self.rpd)
        assert self.rt.create()
        target = QQuickRenderTarget.fromRhiRenderTarget(self.rt)
        target.setDevicePixelRatio(self.dpr)
        self.win.setRenderTarget(target)

    def load(self, qml_path):
        comp = QQmlComponent(self.engine, QUrl.fromLocalFile(qml_path))
        self.root = comp.create()
        if self.root is None:
            raise RuntimeError("\n".join(e.toString() for e in comp.errors()))
        self.root.setProperty("width", self.w)
        self.root.setProperty("height", self.h)
        self.root.setParentItem(self.win.contentItem())
        self._comp = comp
        QCoreApplication.sendEvent(self.win, QFocusEvent(QEvent.Type.FocusIn, Qt.FocusReason.ActiveWindowFocusReason))
        self.timer.start()
        return self.root

    def _mark(self):
        self.dirty = True

    def render(self, readback=None):
        if not self.dirty and readback is None:
            return
        self.dirty = False
        self.rc.polishItems()
        self.rc.beginFrame()
        self.rc.sync()
        self.rc.render()
        if readback is not None:
            batch = self.rhi.nextResourceUpdateBatch()
            batch.readBackTexture(QRhiReadbackDescription(self.tex), readback)
            self.rc.commandBuffer().resourceUpdate(batch)
        self.rc.endFrame()
        self.renders += 1

    def grab(self):
        res = QRhiReadbackResult()
        self.render(readback=res)
        s = res.pixelSize
        img = QImage(bytes(res.data), s.width(), s.height(), QImage.Format.Format_RGBA8888)
        return img.copy()

    # ---- entrees simulees ----
    def mouse(self, kind, x, y, button=Qt.MouseButton.LeftButton):
        t = {"move": QEvent.Type.MouseMove, "press": QEvent.Type.MouseButtonPress,
             "release": QEvent.Type.MouseButtonRelease, "dbl": QEvent.Type.MouseButtonDblClick}[kind]
        btn = Qt.MouseButton.NoButton if kind == "move" else button
        btns = button if kind in ("press", "dbl") else Qt.MouseButton.NoButton
        p = QPointF(x, y)
        ev = QMouseEvent(t, p, p, btn, btns, Qt.KeyboardModifier.NoModifier)
        QCoreApplication.sendEvent(self.win, ev)

    def click(self, x, y):
        self.mouse("move", x, y)
        self.mouse("press", x, y)
        self.mouse("release", x, y)

    def key(self, key, text="", mods=Qt.KeyboardModifier.NoModifier):
        QCoreApplication.sendEvent(self.win, QKeyEvent(QEvent.Type.KeyPress, key, mods, text))
        QCoreApplication.sendEvent(self.win, QKeyEvent(QEvent.Type.KeyRelease, key, mods, text))

    def wheel(self, x, y, dy):
        p = QPointF(x, y)
        from PySide6.QtCore import QPoint
        ev = QWheelEvent(p, p, QPoint(0, 0), QPoint(0, dy), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                         Qt.ScrollPhase.NoScrollPhase, False)
        QCoreApplication.sendEvent(self.win, ev)
