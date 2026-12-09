"""Chemins : ressources de l'appli (dev ou empaquetee), donnees utilisateur, cache, ffmpeg."""
import hashlib
import os
import sys

FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    RES = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
else:
    RES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

QML_DIR = os.path.join(RES, "qml")
ASSETS = os.path.join(RES, "assets")
FONTS = os.path.join(ASSETS, "fonts")
ICONS = os.path.join(ASSETS, "icons")
SHADERS = os.path.join(ASSETS, "shaders")


def data_dir():
    d = os.path.abspath(os.environ.get("LECTEUR_DATA") or os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Lecteur"))
    os.makedirs(d, exist_ok=True)
    return d


def cache_dir():
    d = os.environ.get("LECTEUR_CACHE") or os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Lecteur", "cache")
    d = os.path.abspath(d)
    os.makedirs(d, exist_ok=True)
    return d


def media_key(path):
    """Cle de cache stable d'un fichier : chemin + taille + date de modification."""
    try:
        st = os.stat(path)
        sig = f"{os.path.normcase(os.path.abspath(path))}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        sig = os.path.normcase(os.path.abspath(path))
    return hashlib.sha1(sig.encode("utf-8")).hexdigest()[:20]


def media_cache(path):
    d = os.path.join(cache_dir(), media_key(path))
    os.makedirs(d, exist_ok=True)
    return d


def ffmpeg_exe():
    d = os.path.join(RES, "ffmpeg")
    cand = [os.path.join(d, n) for n in (sorted(os.listdir(d)) if os.path.isdir(d) else []) if n.lower().endswith(".exe")]
    for c in cand:
        if os.path.isfile(c):
            return c
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


# processus fils : jamais de console, priorite basse (ne pas gener la lecture)
CREATE_NO_WINDOW = 0x08000000
BELOW_NORMAL = 0x00004000
SUBPROC_FLAGS = CREATE_NO_WINDOW | BELOW_NORMAL
