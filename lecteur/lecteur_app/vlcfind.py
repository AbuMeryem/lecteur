"""Trouve le libVLC 64 bits installe (registre, Program Files) et prepare python-vlc."""
import os
import struct
import sys

_found = None


def _is_64bit_dll(path):
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
        off = struct.unpack_from("<I", head, 0x3C)[0]
        machine = struct.unpack_from("<H", head, off + 4)[0]
        return machine == 0x8664
    except Exception:
        return False


def _candidates():
    env = os.environ.get("LECTEUR_VLC_DIR")
    if env:
        yield env
        return
    # moteur embarque a cote de Lecteur.exe (tools/embarquer_vlc.py) : l'appli marche sans VLC installe
    if getattr(sys, "frozen", False):
        yield os.path.join(os.path.dirname(sys.executable), "vlc")
    try:
        import winreg
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\VideoLAN\VLC", 0, winreg.KEY_READ | view) as k:
                        d, _ = winreg.QueryValueEx(k, "InstallDir")
                        if d:
                            yield d
                except OSError:
                    pass
    except ImportError:
        pass
    for base in (os.environ.get("ProgramW6432"), os.environ.get("ProgramFiles"), r"C:\Program Files"):
        if base:
            yield os.path.join(base, "VideoLAN", "VLC")


def locate():
    """Renvoie (dossier, None) si un VLC 64 bits utilisable est trouve, sinon (None, raison)."""
    reason = "absent"
    for d in _candidates():
        dll = os.path.join(d, "libvlc.dll")
        if os.path.isfile(dll):
            if _is_64bit_dll(dll):
                return d, None
            reason = "32bits"
    return None, reason


def load():
    """Importe python-vlc en le branchant sur le VLC trouve. Renvoie (module vlc, dossier) ou (None, raison)."""
    global _found
    if _found:
        return _found
    d, reason = locate()
    if not d:
        return None, reason
    os.environ["PYTHON_VLC_LIB_PATH"] = os.path.join(d, "libvlc.dll")
    os.environ["PYTHON_VLC_MODULE_PATH"] = os.path.join(d, "plugins")
    try:
        os.add_dll_directory(d)
    except (OSError, AttributeError):
        pass
    try:
        import vlc  # noqa
        vlc.libvlc_get_version()
    except Exception as e:  # DLL illisible, version incompatible
        print("libVLC inutilisable :", repr(e), file=sys.stderr)
        return None, "casse"
    _found = (vlc, d)
    return _found
