"""Genere les icones SVG de l'appli a partir des symboles de la maquette (memes traces).
Le chiffre "5" des icones de saut est converti en contours (Instrument Sans gras) pour ne dependre d'aucune police.
Couleur : blanc de la maquette (#F7F5F3). Usage : python tools/build_icons.py"""
import io
import os

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
OUT = os.path.join(APP, "assets", "icons")
FONT = os.path.join(APP, "assets", "fonts", "InstrumentSans-VF.ttf")
INK = "#F7F5F3"
DARK = "#0C0B09"


def digits_path(text):
    f = TTFont(FONT)
    f = instancer.instantiateVariableFont(f, {"wght": 700, "wdth": 100})
    gs = f.getGlyphSet()
    cmap = f.getBestCmap()
    upm = f["head"].unitsPerEm
    size, cx, base = 8.4, 12.0, 16.3
    s = size / upm
    names = [cmap[ord(c)] for c in text]
    adv = sum(gs[n].width for n in names)
    x = cx - adv * s / 2
    out = []
    for n in names:
        pen = SVGPathPen(gs)
        tp = TransformPen(pen, (s, 0, 0, -s, x, base))
        gs[n].draw(tp)
        out.append(pen.getCommands())
        x += gs[n].width * s
    return " ".join(out)


def svg(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">{body}</svg>\n'


def loop(c):
    return (f'<path fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" '
            f'd="M4.5 11.5V10a3.5 3.5 0 0 1 3.5-3.5h11.5M16.5 3.5l3 3-3 3'
            f'M19.5 12.5V14a3.5 3.5 0 0 1-3.5 3.5H4.5M7.5 20.5l-3-3 3-3"/>')


def build():
    os.makedirs(OUT, exist_ok=True)
    ten = digits_path("5")       # sauts de 5 s (comme les fleches du clavier, 11/12)
    c = INK
    icons = {
        "play": f'<path fill="{c}" d="M7.2 4.6c0-1.2 1.3-1.9 2.3-1.3l10.3 6.4c1 .6 1 2 0 2.6L9.5 18.7c-1 .6-2.3-.1-2.3-1.3z"/>',
        # « Episode suivant » : bouton blanc, triangle sombre
        "play-dark": f'<path fill="{DARK}" d="M7.2 4.6c0-1.2 1.3-1.9 2.3-1.3l10.3 6.4c1 .6 1 2 0 2.6L9.5 18.7c-1 .6-2.3-.1-2.3-1.3z"/>',
        "pause": f'<rect fill="{c}" x="6" y="4" width="4.2" height="16" rx="1.3"/><rect fill="{c}" x="13.8" y="4" width="4.2" height="16" rx="1.3"/>',
        "back5": f'<path fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M12 5A8 8 0 1 1 5.07 9"/>'
                  f'<path fill="{c}" stroke="{c}" stroke-width="1" stroke-linejoin="round" d="M8.4 5l4.2-2.8v5.6z"/>'
                  f'<path fill="{c}" d="{ten}"/>',
        "fwd5": f'<path fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M12 5A8 8 0 1 0 18.93 9"/>'
                 f'<path fill="{c}" stroke="{c}" stroke-width="1" stroke-linejoin="round" d="M15.6 5l-4.2-2.8v5.6z"/>'
                 f'<path fill="{c}" d="{ten}"/>',
        # lecture en boucle (facon SF Symbols "repeat") ; variante sombre pour l'etat actif sur pastille blanche
        "loop": loop(c),
        "loop-on": loop(DARK),
        "cc": f'<rect x="3" y="5" width="18" height="14" rx="3.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
              f'<path stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M7 12.5h6M15.5 12.5H17M7 15.5h2.5M12 15.5h5"/>',
        "audio": f'<path fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M5 10v4M9 7v10M13 4.5v15M17 8v8M21 11v2"/>',
        "more": f'<circle cx="5.5" cy="12" r="1.9" fill="{c}"/><circle cx="12" cy="12" r="1.9" fill="{c}"/><circle cx="18.5" cy="12" r="1.9" fill="{c}"/>',
        "vol": f'<path fill="{c}" d="M3.5 9.6c0-.6.4-1 1-1h2.7l4.2-3.6c.6-.5 1.6-.1 1.6.8v12.4c0 .9-1 1.3-1.6.8l-4.2-3.6H4.5c-.6 0-1-.4-1-1z"/>'
               f'<path fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M16 9.2a4 4 0 0 1 0 5.6M18.6 6.8a7.5 7.5 0 0 1 0 10.4"/>',
        "mute": f'<path fill="{c}" d="M3.5 9.6c0-.6.4-1 1-1h2.7l4.2-3.6c.6-.5 1.6-.1 1.6.8v12.4c0 .9-1 1.3-1.6.8l-4.2-3.6H4.5c-.6 0-1-.4-1-1z"/>'
                f'<path stroke="{c}" stroke-width="1.8" stroke-linecap="round" d="M16.5 9.5l5 5M21.5 9.5l-5 5"/>',
        "pip": f'<rect x="2.5" y="4.5" width="19" height="15" rx="3.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
               f'<rect x="12" y="11.5" width="7" height="5.5" rx="1.6" fill="{c}"/>',
        # sortie de l'image dans l'image : la petite fenetre remonte en haut a gauche
        "pipexit": f'<rect x="2.5" y="4.5" width="19" height="15" rx="3.5" fill="none" stroke="{c}" stroke-width="1.8"/>'
                   f'<rect x="5" y="7" width="7" height="5.5" rx="1.6" fill="{c}"/>',
        "full": f'<path fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="M14.5 4.5h5v5M19.5 4.5l-5.8 5.8M9.5 19.5h-5v-5M4.5 19.5l5.8-5.8"/>',
        "fullexit": f'<path fill="none" stroke="{c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" d="M19.5 9.5h-5v-5M14.5 9.5l5.8-5.8M4.5 14.5h5v5M9.5 14.5l-5.8 5.8"/>',
        "chev": f'<path fill="none" stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="M15 5l-7 7 7 7"/>',
        "check": f'<path fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" d="M4.5 12.5l5 5 10-11"/>',
        # boutons de fenetre (traits fins, meme langage que les icones)
        "win-min": f'<path stroke="{c}" stroke-width="1.6" stroke-linecap="round" d="M6.5 12h11"/>',
        "win-max": f'<rect x="6.5" y="6.5" width="11" height="11" rx="2.2" fill="none" stroke="{c}" stroke-width="1.6"/>',
        "win-restore": f'<rect x="6" y="8.5" width="9.5" height="9.5" rx="2" fill="none" stroke="{c}" stroke-width="1.6"/>'
                       f'<path fill="none" stroke="{c}" stroke-width="1.6" stroke-linecap="round" d="M9 6h7a2 2 0 0 1 2 2v7"/>',
        "win-close": f'<path stroke="{c}" stroke-width="1.6" stroke-linecap="round" d="M7 7l10 10M17 7L7 17"/>',
    }
    for name, body in icons.items():
        with open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8") as f:
            f.write(svg(body))
    # coche sombre (vitesse selectionnee sur fond blanc) : non utilisee pour l'instant
    print("icones :", len(icons), "->", OUT)


if __name__ == "__main__":
    build()
