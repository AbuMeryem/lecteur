"""Enregistre Lecteur aupres de Windows comme lecteur video (HKCU, sans droits admin).

Cree le ProgID « Lecteur.Video », les « Capabilities » et l'entree RegisteredApplications, puis ajoute
Lecteur aux « Ouvrir avec » de chaque extension. Windows interdit a un programme de se declarer lui-meme
application par defaut (hash UserChoice / UserChoiceLatest) : la derniere etape est le bouton
« Definir par defaut » de la page Parametres > Applications par defaut > Lecteur (ouverte par --ouvrir).

Usage : python associer.py <chemin\\Lecteur.exe> [--ouvrir]
"""
import ctypes
import subprocess
import sys
import winreg

EXTS = ["mkv", "mp4", "m4v", "avi", "mov", "wmv", "webm", "flv", "f4v", "ts", "m2ts", "mts", "mpg", "mpeg",
        "vob", "ogv", "3gp", "3g2", "divx", "asf", "rm", "rmvb", "mxf", "m2v", "mpv", "hevc", "264", "265"]
PROGID = "Lecteur.Video"
# sons (11/12) : ouverts en arriere-plan (fenetre reduite, voir main.AUDIO_EXT)
AUDIO_EXTS = ["mp3", "flac", "m4a", "wav", "ogg", "oga", "opus", "aac", "wma", "aiff", "aif", "ape", "alac",
              "mka", "ac3", "dts", "mpc", "wv"]
PROGID_AUDIO = "Lecteur.Audio"
CAPS = r"Software\Lecteur\Capabilities"


def setv(root, path, name, value, kind=winreg.REG_SZ):
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_WRITE) as k:
        winreg.SetValueEx(k, name, 0, kind, value)


def main():
    exe = sys.argv[1]
    H = winreg.HKEY_CURRENT_USER
    cls = r"Software\Classes"
    # ProgID
    setv(H, rf"{cls}\{PROGID}", "", "Vidéo")
    setv(H, rf"{cls}\{PROGID}", "FriendlyTypeName", "Vidéo")
    setv(H, rf"{cls}\{PROGID}\DefaultIcon", "", f'"{exe}",0')
    setv(H, rf"{cls}\{PROGID}\shell", "", "open")
    setv(H, rf"{cls}\{PROGID}\shell\open", "FriendlyAppName", "WatchTheHeck")
    setv(H, rf"{cls}\{PROGID}\shell\open\command", "", f'"{exe}" "%1"')
    setv(H, rf"{cls}\{PROGID_AUDIO}", "", "Audio")
    setv(H, rf"{cls}\{PROGID_AUDIO}", "FriendlyTypeName", "Audio")
    setv(H, rf"{cls}\{PROGID_AUDIO}\DefaultIcon", "", f'"{exe}",0')
    setv(H, rf"{cls}\{PROGID_AUDIO}\shell", "", "open")
    setv(H, rf"{cls}\{PROGID_AUDIO}\shell\open", "FriendlyAppName", "WatchTheHeck")
    setv(H, rf"{cls}\{PROGID_AUDIO}\shell\open\command", "", f'"{exe}" "%1"')
    # Applications\Lecteur.exe (liste « Ouvrir avec »)
    app = rf"{cls}\Applications\Lecteur.exe"
    setv(H, app, "FriendlyAppName", "WatchTheHeck")
    setv(H, rf"{app}\shell\open\command", "", f'"{exe}" "%1"')
    # Capabilities + RegisteredApplications (page « Applications par defaut »)
    setv(H, CAPS, "ApplicationName", "WatchTheHeck")
    setv(H, CAPS, "ApplicationDescription", "Lecteur vidéo et audio WatchTheHeck")
    setv(H, CAPS, "ApplicationIcon", f'"{exe}",0')
    for e in EXTS + AUDIO_EXTS:
        pid = PROGID_AUDIO if e in AUDIO_EXTS else PROGID
        setv(H, rf"{app}\SupportedTypes", f".{e}", "")
        setv(H, rf"{CAPS}\FileAssociations", f".{e}", pid)
        setv(H, rf"{cls}\.{e}\OpenWithProgids", pid, b"", winreg.REG_NONE)
    setv(H, r"Software\RegisteredApplications", "Lecteur", CAPS)
    # previent l'Explorateur que les associations ont change
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    print("enregistre :", len(EXTS) + len(AUDIO_EXTS), "extensions ->", exe)
    if "--ouvrir" in sys.argv:
        subprocess.run(["explorer.exe", "ms-settings:defaultapps?registeredAppUser=Lecteur"])


if __name__ == "__main__":
    main()
