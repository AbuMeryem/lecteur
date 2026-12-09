"""Session audio Windows de l'appli (melangeur de volume). VLC (mmdevice) regle le volume et la coupure de
CETTE session, et Windows les memorise pour l'exe : une session restee a 0 % rend l'appli muette a vie,
quel que soit le volume affiche dans l'appli. On la lit et on la repare au demarrage de la lecture."""
import os
import sys


def _session(pid=None):
    """ISimpleAudioVolume de la session de ce processus, ou None (pas encore de flux audio, pycaw absent)."""
    pid = pid or os.getpid()
    try:
        from pycaw.pycaw import AudioUtilities, ISimpleAudioVolume
        for s in AudioUtilities.GetAllSessions():
            if s.ProcessId == pid:
                return s._ctl.QueryInterface(ISimpleAudioVolume)
    except Exception as e:
        print("session audio :", repr(e), file=sys.stderr, flush=True)
    return None


def state(pid=None):
    """(niveau 0..1, coupee) de la session, ou None."""
    v = _session(pid)
    if v is None:
        return None
    return round(float(v.GetMasterVolume()), 4), bool(v.GetMute())


def expected(app_volume):
    """Niveau de session que VLC 3 (mmdevice) pose pour un volume d'appli : courbe cubique (mesure : 0,37 -> 0,0507)."""
    return min(1.0, max(0.0, app_volume)) ** 3


def repair(app_volume):
    """Session a ~0 alors que le volume de l'appli ne l'est pas : remise directement au niveau attendu (jamais
    plus fort que ce que l'appli demande). Renvoie True si une reparation a eu lieu."""
    want = expected(app_volume)
    if want < 0.01:                      # volume d'appli tres bas : un niveau minuscule est normal
        return False
    v = _session()
    if v is None:
        return False
    try:
        lvl = v.GetMasterVolume()
        if lvl < 0.005:                  # seulement le cas "bloquee a 0 %" (un reglage du melangeur est respecte)
            v.SetMasterVolume(want, None)
            print(f"session audio a {lvl:.3f} pour {want:.3f} attendu : reparee", file=sys.stderr, flush=True)
            return True
    except Exception as e:
        print("session audio :", repr(e), file=sys.stderr, flush=True)
    return False
