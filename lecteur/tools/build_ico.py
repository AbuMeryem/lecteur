"""Icone de l'appli : carre arrondi sombre (couleur de l'accueil) et triangle de lecture blanc aux coins adoucis,
decale vers la droite pour le centrage optique. Ecrit assets/lecteur.ico (PNG 16..256) et assets/lecteur.png."""
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def render(n):
    img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = n * 0.0625 if n >= 32 else 0.5
    r = QRectF(m, m, n - 2 * m, n - 2 * m)
    bg = QPainterPath()
    bg.addRoundedRect(r, r.width() * 0.225, r.width() * 0.225)
    p.fillPath(bg, QColor("#1C1A18"))
    if n >= 32:                                       # filet clair d'1 px en haut de la plaque (bord de verre)
        p.setPen(QPen(QColor(255, 255, 255, 30), max(1.0, n / 128)))
        p.drawPath(bg)
    # triangle : hauteur 44 % de la plaque, centre optique decale de 4 %
    s = r.width()
    h = s * 0.44
    w = h * 0.88
    cx = r.center().x() + s * 0.04
    cy = r.center().y()
    a = QPointF(cx - w / 2, cy - h / 2)
    b = QPointF(cx + w / 2, cy)
    c = QPointF(cx - w / 2, cy + h / 2)
    tri = QPainterPath(a)
    tri.lineTo(b)
    tri.lineTo(c)
    tri.closeSubpath()
    pen = QPen(QColor("#F7F5F3"), s * 0.07)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(QColor("#F7F5F3"))
    p.drawPath(tri)
    p.end()
    return img


def png_bytes(img):
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def main():
    QGuiApplication(sys.argv)
    blobs = [(n, png_bytes(render(n))) for n in SIZES]
    head = struct.pack("<HHH", 0, 1, len(blobs))
    off = 6 + 16 * len(blobs)
    dirs, data = b"", b""
    for n, b in blobs:
        dirs += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), off + len(data))
        data += b
    with open(os.path.join(ASSETS, "lecteur.ico"), "wb") as f:
        f.write(head + dirs + data)
    render(256).save(os.path.join(ASSETS, "lecteur.png"))
    # planche de controle
    sheet = QImage(600, 300, QImage.Format.Format_ARGB32)
    sheet.fill(QColor("#3A3A3A"))
    p = QPainter(sheet)
    x = 10
    for n in SIZES:
        p.drawImage(x, 10, render(n))
        x += n + 10 if n < 256 else 0
    p.drawImage(320, 20, render(256))
    p.end()
    sheet.save(os.path.join(HERE, "..", "..", "_captures", "app", "icone-planche.png"))
    print("ok")


if __name__ == "__main__":
    main()
