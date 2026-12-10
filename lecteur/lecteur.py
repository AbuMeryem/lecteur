"""Lecteur : lancement (python lecteur.py [fichier] ou Lecteur.exe [fichier])."""
import os
import sys

if os.environ.get("LECTEUR_JOURNAL"):              # essais : journal impose
    _log = open(os.environ["LECTEUR_JOURNAL"], "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log
elif sys.stderr is None or sys.stdout is None:      # exe sans console : journal dans %APPDATA%\Lecteur
    d = os.environ.get("LECTEUR_DATA") or os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Lecteur")
    if "--selftest" in sys.argv[:-1]:              # essais automatiques : journal a cote des captures
        d = os.path.abspath(sys.argv[sys.argv.index("--selftest") + 1])
    os.makedirs(d, exist_ok=True)
    log = open(os.path.join(d, "journal.txt"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log

import time  # noqa: E402
print("--- lancement", time.strftime("%Y-%m-%d %H:%M:%S"), flush=True)

from lecteur_app import gpu  # noqa: E402

_gpu = gpu.choose()                                 # carte de rendu, avant toute fenetre (voir gpu.py)
if _gpu:
    print(_gpu, flush=True)

from lecteur_app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
