"""Apres une mise a jour qui change l'icone : Windows garde l'ancienne image des raccourcis (Bureau, menu
Demarrer, barre des taches) tant que leur source d'icone ne change pas de nom (constate le 11/12 : chemin de
l'exe identique -> cache jamais relu). Au 1er lancement d'une nouvelle icone, on copie lecteur.ico sous un nom
qui depend de son contenu et on y fait pointer les raccourcis de cet exe : nouveau nom = image relue."""
import ctypes
import hashlib
import os
import shutil
import subprocess
import sys

from . import jobs, paths

PS = r"""
$s = New-Object -ComObject WScript.Shell
$exe = $env:WTH_EXE.ToLower()
$dirs = @([Environment]::GetFolderPath('Desktop'),
          (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'),
          (Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar'))
foreach ($d in $dirs) {
  if (-not (Test-Path -LiteralPath $d)) { continue }
  Get-ChildItem -LiteralPath $d -Filter *.lnk -Recurse -Depth 1 -EA 0 | ForEach-Object {
    $l = $s.CreateShortcut($_.FullName)
    if ($l.TargetPath -and $l.TargetPath.ToLower() -eq $exe -and $l.IconLocation -ne ($env:WTH_ICO + ',0')) {
      $l.IconLocation = $env:WTH_ICO + ',0'; $l.Save(); $_.FullName
    }
  }
}
"""


def refresh_shortcut_icons():
    """A appeler au demarrage de l'exe installe ; ne fait rien si l'icone n'a pas change."""
    if not paths.FROZEN or sys.platform != "win32":
        return
    # essai (donnees ailleurs) : ne jamais toucher aux vrais raccourcis. Le 25/12 un essai les a fait pointer vers
    # une icone de son dossier, efface ensuite : fichier blanc sur le Bureau.
    if os.environ.get("LECTEUR_DATA"):
        return
    jobs.background(_run)


def _run():
    try:
        src = os.path.join(paths.ASSETS, "lecteur.ico")
        with open(src, "rb") as f:
            h = hashlib.sha1(f.read()).hexdigest()[:10]
        d = os.path.join(paths.data_dir(), "icones")
        stamp = os.path.join(d, "actuelle.txt")
        if os.path.isfile(stamp) and open(stamp, encoding="utf-8").read().strip() == h:
            return
        os.makedirs(d, exist_ok=True)
        ico = os.path.join(d, f"watchtheheck-{h}.ico")
        if not os.path.isfile(ico):
            shutil.copyfile(src, ico)
        env = dict(os.environ, WTH_EXE=os.path.abspath(sys.executable), WTH_ICO=ico)
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS], env=env,
                             capture_output=True, text=True, timeout=60, creationflags=0x08000000).stdout
        sh = ctypes.windll.shell32
        for lnk in [l.strip() for l in out.splitlines() if l.strip()]:
            sh.SHChangeNotify(0x00002000, 0x0005, ctypes.c_wchar_p(lnk), None)   # SHCNE_UPDATEITEM, chemin
        sh.SHChangeNotify(0x08000000, 0, None, None)                             # SHCNE_ASSOCCHANGED
        with open(stamp, "w", encoding="utf-8") as f:
            f.write(h)
        print("icone des raccourcis mise a jour :", h, flush=True)
    except Exception as e:
        print("icone des raccourcis :", repr(e), flush=True)
