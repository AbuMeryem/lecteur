"""Notre lettre pour les sous-titres que VLC dessine lui-meme (relais quand notre texte tarde, voir Player.GAP_S).

VLC 3 ne trouve que les polices declarees dans Windows (DirectWrite) : une police chargee par AddFontResourceEx, privee
ou de session, lui reste invisible (mesure le 27/12). On l'installe donc pour l'utilisateur courant, sans droits
administrateur, comme le fait « Installer » dans l'Explorateur : fichier + valeur HKCU. En echec, VLC garde Arial."""
import ctypes
import os
import shutil
import sys
import winreg

from . import paths

FAMILLE = "WTH Sous-titres"
FICHIER = "WthSousTitres.ttf"
CLE = r"Software\Microsoft\Windows NT\CurrentVersion\Fonts"
VALEUR = FAMILLE + " (TrueType)"
# 5,3 % de la hauteur, contour noir fin, bas du bloc vers 90 % : au plus pres de PlayerView.qml (subText)
ARGS = ["--freetype-font=" + FAMILLE, "--freetype-rel-fontsize=19", "--freetype-outline-thickness=3",
        "--freetype-shadow-opacity=0", "--sub-margin=60"]


def installer():
    """A appeler avant de creer l'instance VLC. Ne fait rien si la police est deja en place."""
    if sys.platform != "win32" or os.environ.get("LECTEUR_DATA"):       # essai : on ne touche pas a Windows
        return
    try:
        src = os.path.join(paths.FONTS, FICHIER)
        dst = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts", FICHIER)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, CLE, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                deja = winreg.QueryValueEx(k, VALEUR)[0]
            except OSError:
                deja = None
            if deja == dst and os.path.isfile(dst):
                return
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if not os.path.isfile(dst):
                shutil.copyfile(src, dst)
            winreg.SetValueEx(k, VALEUR, 0, winreg.REG_SZ, dst)
        ctypes.windll.gdi32.AddFontResourceW(dst)
    except Exception as e:
        print("police des sous-titres :", repr(e), flush=True)
