"""Icone WatchTheHeck : triangle de lecture en verre sur plaque noire (rendu choisi le 09/12, assets/icone-source.png).
- 24 px et plus : l'image source, fond blanc retire (remplissage depuis les bords), plaque recentree ;
- 16 et 20 px : le verre deviendrait une tache grise, on redessine la meme icone
  en vectoriel net (plaque noire, triangle clair aux coins adoucis), comme le font les icones d'Apple a 16 px.
Ecrit assets/lecteur.ico (PNG 16..256), assets/lecteur.png (256) et une planche de controle."""
import collections
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen)

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "assets")
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
SMALL = 20                     # 24 px et plus : le verre (le menu Demarrer affiche du 24-32 px, 11/12)
FILL = 0.90                    # la plaque occupe 90 % du carre (marges des icones Windows 11)


def detoure(src):
    """Fond blanc relie aux bords -> transparent ; renvoie l'image recadree sur la plaque."""
    img = src.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    bits = img.constBits().tobytes()
    def light(i):
        b, g, r = bits[4 * i], bits[4 * i + 1], bits[4 * i + 2]
        return min(r, g, b) >= 238
    bg = bytearray(w * h)
    q = collections.deque()
    for x in range(w):
        q.extend((x, (h - 1) * w + x))
    for y in range(h):
        q.extend((y * w, y * w + w - 1))
    while q:
        i = q.popleft()
        if bg[i] or not light(i):
            continue
        bg[i] = 1
        x, y = i % w, i // w
        if x > 0: q.append(i - 1)
        if x < w - 1: q.append(i + 1)
        if y > 0: q.append(i - w)
        if y < h - 1: q.append(i + w)
    # erosion de 2 px : retire le liseré clair melange au blanc sur le pourtour
    for _ in range(2):
        nb = bytearray(bg)
        for i in range(w, w * h - w):
            if not bg[i] and (bg[i - 1] or bg[i + 1] or bg[i - w] or bg[i + w]):
                nb[i] = 1
        bg = nb
    out = QImage(w, h, QImage.Format.Format_ARGB32)
    data = bytearray(bits)
    x0, y0, x1, y1 = w, h, 0, 0
    for i in range(w * h):
        if bg[i]:
            data[4 * i:4 * i + 4] = b"\0\0\0\0"
        else:
            x, y = i % w, i // w
            x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
    out = QImage(bytes(data), w, h, 4 * w, QImage.Format.Format_ARGB32).copy()
    print("plaque", x0, y0, x1, y1)
    return out.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)


def depuis_image(plate, n):
    img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    s = n * FILL
    # reduction par paliers de 2 (filtre propre), puis a la taille exacte
    cur = plate.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    while cur.width() > 2 * s:
        cur = cur.scaled(cur.width() // 2, cur.height() // 2, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    k = s / max(cur.width(), cur.height())
    cur = cur.scaled(round(cur.width() * k), round(cur.height() * k), Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    p = QPainter(img)
    p.drawImage((n - cur.width()) // 2, (n - cur.height()) // 2, cur)
    p.end()
    return img


def vectoriel(n):
    img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = max(0.5, n * (1 - FILL) / 2)
    r = QRectF(m, m, n - 2 * m, n - 2 * m)
    plate = QPainterPath()
    plate.addRoundedRect(r, r.width() * 0.27, r.width() * 0.27)
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QColor("#1A1C20"))
    g.setColorAt(1, QColor("#050506"))
    p.fillPath(plate, g)
    p.setPen(QPen(QColor(255, 255, 255, 46), max(1.0, n / 32)))       # bord de verre de la plaque
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(plate)
    s = r.width()
    h = s * 0.46
    w = h * 0.90
    cx = r.center().x() + s * 0.045                                   # centre optique, comme la source
    cy = r.center().y()
    tri = QPainterPath(QPointF(cx - w / 2, cy - h / 2))
    tri.lineTo(QPointF(cx + w / 2, cy))
    tri.lineTo(QPointF(cx - w / 2, cy + h / 2))
    tri.closeSubpath()
    tg = QLinearGradient(QPointF(cx - w / 2, cy - h / 2), QPointF(cx + w / 2, cy + h / 2))
    tg.setColorAt(0, QColor("#FFFFFF"))
    tg.setColorAt(1, QColor("#C9D0DA"))
    pen = QPen(tg, s * 0.08)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(tg)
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
    QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
    plate = detoure(QImage(os.path.join(ASSETS, "icone-source.png")))
    render = lambda n: vectoriel(n) if n <= SMALL else depuis_image(plate, n)
    imgs = {n: render(n) for n in SIZES}
    blobs = [(n, png_bytes(imgs[n])) for n in SIZES]
    head = struct.pack("<HHH", 0, 1, len(blobs))
    off = 6 + 16 * len(blobs)
    dirs, data = b"", b""
    for n, b in blobs:
        dirs += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(b), off + len(data))
        data += b
    with open(os.path.join(ASSETS, "lecteur.ico"), "wb") as f:
        f.write(head + dirs + data)
    imgs[256].save(os.path.join(ASSETS, "lecteur.png"))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "_captures", "app", "icone-planche.png")
    for fond, y in (("#202020", 0), ("#F3F3F3", 300)):                 # barre des taches sombre et claire
        pass
    sheet = QImage(700, 560, QImage.Format.Format_ARGB32)
    sheet.fill(QColor("#202020"))
    p = QPainter(sheet)
    p.fillRect(0, 280, 700, 280, QColor("#F3F3F3"))
    for y0 in (10, 290):
        x = 10
        for n in SIZES[:-1]:
            # petites tailles agrandies x4 a cote pour juger les pixels
            p.drawImage(x, y0, imgs[n])
            x += n + 12
        p.drawImage(430, y0, imgs[256])
        for i, n in enumerate((16, 24, 32)):
            big = imgs[n].scaled(n * 4, n * 4, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
            p.drawImage(10 + i * 140, y0 + 130, big)
    p.end()
    sheet.save(out)
    print("ok", out)


if __name__ == "__main__":
    main()
