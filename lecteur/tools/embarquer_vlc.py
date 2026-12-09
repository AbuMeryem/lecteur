"""Embarque le moteur libVLC (64 bits) dans un Lecteur construit, pour qu'il marche sans VLC installe.

Usage : python embarquer_vlc.py <dossier Lecteur construit> [dossier VLC source]
Copie libvlc.dll, libvlccore.dll, les modules (sauf l'interface graphique de VLC, inutile ici), les filtres
audio HRTF et la licence, puis regenere le cache des modules. libVLC est sous LGPL 2.1 : la licence (COPYING.txt)
est copiee avec, le code source de VLC est disponible sur https://code.videolan.org/videolan/vlc."""
import os
import shutil
import subprocess
import sys

DST_APP = os.path.abspath(sys.argv[1])
SRC = sys.argv[2] if len(sys.argv) > 2 else r"C:\Program Files\VideoLAN\VLC"
DST = os.path.join(DST_APP, "vlc")
SKIP_PLUGINS = {"gui"}

assert os.path.isfile(os.path.join(DST_APP, "Lecteur.exe")), "pas un dossier Lecteur construit : " + DST_APP
assert os.path.isfile(os.path.join(SRC, "libvlc.dll")), "VLC introuvable : " + SRC
if os.path.exists(DST):
    sys.exit("existe deja : " + DST)
os.makedirs(DST)
for f in ("libvlc.dll", "libvlccore.dll", "COPYING.txt", "AUTHORS.txt"):
    shutil.copy2(os.path.join(SRC, f), DST)
shutil.copytree(os.path.join(SRC, "hrtfs"), os.path.join(DST, "hrtfs"))
shutil.copytree(os.path.join(SRC, "plugins"), os.path.join(DST, "plugins"),
                ignore=lambda d, names: {n for n in names if (os.path.samefile(d, os.path.join(SRC, "plugins"))
                                                             and n in SKIP_PLUGINS) or n == "plugins.dat"})
# cache des modules (sinon libVLC les re-analyse a chaque demarrage)
subprocess.run([os.path.join(SRC, "vlc-cache-gen.exe"), os.path.join(DST, "plugins")], check=True,
               creationflags=0x08000000)
taille = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(DST) for f in fs)
print("moteur embarque :", DST, round(taille / 2**20), "Mo")
