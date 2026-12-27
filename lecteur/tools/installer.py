"""Installe WatchTheHeck pour l'utilisateur courant, sans droits administrateur et sans toucher l'appli par defaut :
- raccourci « WatchTheHeck » sur le Bureau et dans le menu Demarrer ;
- entree « Ouvrir avec > WatchTheHeck » pour les formats video (HKCU, Applications\\Lecteur.exe + OpenWithList).
Usage : python installer.py [chemin\\Lecteur.exe]   |   python installer.py --retirer"""
import ctypes
import os
import subprocess
import sys
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.abspath(os.path.join(HERE, "..", "..", "dist", "Lecteur", "Lecteur.exe"))
EXTS = (".mp4", ".m4v", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".flv", ".mpg", ".mpeg", ".ts", ".m2ts",
        ".mts", ".3gp", ".ogv", ".vob", ".divx", ".asf", ".rm", ".rmvb", ".f4v")
APPKEY = r"Software\Classes\Applications\Lecteur.exe"


def desktop():
    k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                       r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
    v, _ = winreg.QueryValueEx(k, "Desktop")
    return os.path.expandvars(v)


def start_menu():
    return os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs")


def shortcut(exe, folder):
    lnk = os.path.join(folder, "WatchTheHeck.lnk")
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:L_LNK);"
          "$s.TargetPath=$env:L_EXE;$s.WorkingDirectory=$env:L_DIR;$s.IconLocation=$env:L_EXE+',0';"
          "$s.Description='Lecteur video et audio WatchTheHeck';$s.Save()")
    env = dict(os.environ, L_LNK=lnk, L_EXE=exe, L_DIR=os.path.dirname(exe))
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env, check=True,
                   creationflags=0x08000000)
    return lnk


def setv(path, name, value):
    k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE)
    winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
    winreg.CloseKey(k)


def open_with(exe):
    setv(APPKEY, "FriendlyAppName", "WatchTheHeck")
    setv(APPKEY + r"\DefaultIcon", "", f'"{exe}",0')
    setv(APPKEY + r"\shell\open", "FriendlyAppName", "WatchTheHeck")
    setv(APPKEY + r"\shell\open\command", "", f'"{exe}" "%1"')
    for e in EXTS:
        setv(APPKEY + r"\SupportedTypes", e, "")
        winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{e}\OpenWithList\Lecteur.exe", 0,
                           winreg.KEY_SET_VALUE).Close()
    notify()


def delete_tree(root, path):
    try:
        k = winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS)
    except OSError:
        return
    while True:
        try:
            sub = winreg.EnumKey(k, 0)
        except OSError:
            break
        delete_tree(root, path + "\\" + sub)
    winreg.CloseKey(k)
    winreg.DeleteKey(root, path)


def remove():
    delete_tree(winreg.HKEY_CURRENT_USER, APPKEY)
    for e in EXTS:
        delete_tree(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{e}\OpenWithList\Lecteur.exe")
    for folder in (desktop(), start_menu()):
        for name in ("WatchTheHeck.lnk", "Lecteur.lnk"):          # Lecteur.lnk : anciennes installations
            lnk = os.path.join(folder, name)
            if os.path.isfile(lnk):
                os.remove(lnk)
    retirer_police()
    notify()


def retirer_police():
    """Police des sous-titres installee par l'appli (lecteur_app/police.py)."""
    ttf = os.path.join(os.environ["LOCALAPPDATA"], "Microsoft", "Windows", "Fonts", "WthSousTitres.ttf")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, "WTH Sous-titres (TrueType)")
        ctypes.windll.gdi32.RemoveFontResourceW(ttf)
        os.remove(ttf)
    except OSError:
        pass                        # absente, ou encore ouverte par un programme


def notify():
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)   # SHCNE_ASSOCCHANGED


def main():
    if "--retirer" in sys.argv:
        remove()
        print("retire")
        return
    exe = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else EXE
    if not os.path.isfile(exe):
        sys.exit(f"introuvable : {exe}")
    for folder in (desktop(), start_menu()):
        print("raccourci :", shortcut(exe, folder))
    open_with(exe)
    print("Ouvrir avec : ok")


if __name__ == "__main__":
    main()
