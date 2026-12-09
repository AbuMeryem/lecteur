"""Videos HDR (PQ / HLG, BT.2020) sur ecran SDR.

libVLC livre des images RGB 8 bits encore codees en PQ/HLG : affichees telles quelles elles sont delavees
(gris, rouges ternes). On les convertit avec la gestion de couleurs de Qt (QColorSpace, adaptation HDR -> SDR) :
- image fixe (vignette d'accueil) : conversion directe ;
- video : table 3D (64^3) calculee une fois par Qt, appliquee par un shader (assets/shaders/hdr.frag),
  donc la video et sa vignette ont exactement le meme rendu.
"""
import os

from . import paths

N = 64            # noeuds par axe
TILES = 8         # 8 x 8 tranches de 64 x 64 -> image 512 x 512


def transfer_of(ffmpeg_info):
    """'pq', 'hlg' ou '' d'apres la sortie de ffmpeg -i (ligne du premier flux video)."""
    for line in ffmpeg_info.splitlines():
        if "Video:" in line:
            if "smpte2084" in line:
                return "pq"
            if "arib-std-b67" in line:
                return "hlg"
            return ""
    return ""


def matrix_of(ffmpeg_info):
    """'bt2020' | 'bt709' | 'bt601' | '' (non indique : l'appli choisit d'apres la hauteur)."""
    for line in ffmpeg_info.splitlines():
        if "Video:" in line:
            if "bt2020" in line:
                return "bt2020"
            if "bt709" in line:
                return "bt709"
            if "bt470bg" in line or "smpte170m" in line:
                return "bt601"
            return ""
    return ""


def _space(kind):
    from PySide6.QtGui import QColorSpace
    tf = QColorSpace.TransferFunction.St2084 if kind == "pq" else QColorSpace.TransferFunction.Hlg
    return QColorSpace(QColorSpace.Primaries.Bt2020, tf)


def to_sdr(img, kind):
    """QImage codee PQ/HLG -> QImage sRGB (thread GUI ou autre)."""
    from PySide6.QtGui import QColorSpace, QImage
    if not kind or img is None or img.isNull():
        return img
    src = img.convertToFormat(QImage.Format.Format_RGBX8888)
    src.setColorSpace(_space(kind))
    out = src.convertedToColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
    return out.convertToFormat(QImage.Format.Format_RGB32)


def lut_path(kind):
    """Chemin de la table (cree au premier besoin)."""
    p = os.path.join(paths.cache_dir(), f"hdr-{kind}-v1.png")
    if os.path.exists(p):
        return p
    from PySide6.QtGui import QImage
    side = N * TILES
    buf = bytearray(side * side * 4)
    lv = [round(i * 255 / (N - 1)) for i in range(N)]
    for b in range(N):
        ox, oy = (b % TILES) * N, (b // TILES) * N
        for g in range(N):
            row = ((oy + g) * side + ox) * 4
            bv, gv = lv[b], lv[g]
            for r in range(N):
                o = row + r * 4
                buf[o] = lv[r]
                buf[o + 1] = gv
                buf[o + 2] = bv
                buf[o + 3] = 255
    img = QImage(bytes(buf), side, side, side * 4, QImage.Format.Format_RGBX8888).copy()
    out = to_sdr(img, kind)
    tmp = p + ".tmp.png"
    out.save(tmp)
    os.replace(tmp, p)
    return p
