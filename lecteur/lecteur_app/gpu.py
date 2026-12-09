"""Choix de la carte graphique de rendu (Windows, avant la creation de la fenetre).

Mesure (_captures\\fps, 09/12) sur PC portable a deux cartes (Intel UHD 630 + NVIDIA RTX 2070) : Qt prend la
1re carte de la liste, l'Intel, qui affiche l'ecran. La chaine d'image de qualite (4K HDR -> calque flottant ->
reduction Lanczos -> table 3D) y coute 16 a 36 ms de GPU par image : images sautees et cadence irreguliere.
Sur la carte dediee : ~1 ms, 0 image sautee, cadence reguliere. Comme un jeu ou mpv avec « GPU hautes
performances », on rend donc sur la carte dediee quand il y en a une, sauf sur batterie (consommation).

LECTEUR_GPU=integre | dedie force le choix ; QT_D3D_ADAPTER_INDEX deja pose n'est jamais remplace."""
import ctypes
import os
import sys
from ctypes import POINTER, byref, c_void_p, c_wchar, c_size_t, c_uint, c_long, c_ulong, Structure

INTEL, AMD, NVIDIA = 0x8086, 0x1002, 0x10DE


class _GUID(Structure):
    _fields_ = [("a", c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


class _DESC1(Structure):
    _fields_ = [("Description", c_wchar * 128), ("VendorId", c_uint), ("DeviceId", c_uint), ("SubSysId", c_uint),
                ("Revision", c_uint), ("DedicatedVideoMemory", c_size_t), ("DedicatedSystemMemory", c_size_t),
                ("SharedSystemMemory", c_size_t), ("LuidLow", c_ulong), ("LuidHigh", c_long), ("Flags", c_uint)]


def adapters():
    """[(index, nom, vendeur, memoire dediee)] dans l'ordre de IDXGIFactory1::EnumAdapters1 (celui de Qt)."""
    dxgi = ctypes.WinDLL("dxgi")
    iid = _GUID(0x770AAE78, 0xF26F, 0x4DBA, (ctypes.c_ubyte * 8)(0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87))
    fac = c_void_p()
    if dxgi.CreateDXGIFactory1(byref(iid), byref(fac)) != 0:
        return []

    def method(obj, idx, *argtypes):
        vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *argtypes)(vtbl[idx])

    res = []
    try:
        i = 0
        while i < 16:
            ad = c_void_p()
            if method(fac, 12, c_uint, POINTER(c_void_p))(fac, i, byref(ad)) != 0:     # EnumAdapters1
                break
            d = _DESC1()
            if method(ad, 10, POINTER(_DESC1))(ad, byref(d)) == 0 and not (d.Flags & 2):  # GetDesc1, pas logiciel
                res.append((i, d.Description, d.VendorId, d.DedicatedVideoMemory))
            method(ad, 2)(ad)                                                             # Release
            i += 1
    finally:
        method(fac, 2)(fac)
    return res


def on_battery():
    class _SPS(Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", c_ulong), ("BatteryFullLifeTime", c_ulong)]
    s = _SPS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(byref(s)):
        return False
    return s.ACLineStatus == 0


def choose():
    """Pose QT_D3D_ADAPTER_INDEX sur la carte dediee si elle existe (et pas sur batterie). Rend un texte pour le journal."""
    if sys.platform != "win32" or os.environ.get("QT_D3D_ADAPTER_INDEX"):
        return ""
    mode = os.environ.get("LECTEUR_GPU", "")
    if mode == "integre":
        return "gpu : carte par defaut (LECTEUR_GPU=integre)"
    try:
        lst = adapters()
    except Exception as e:
        return f"gpu : liste des cartes impossible ({e!r})"
    if len(lst) < 2:
        return ""
    dedicated = [a for a in lst if a[2] in (NVIDIA, AMD) and a[3] >= 512 * 1024 * 1024]
    if not dedicated:
        return ""
    best = max(dedicated, key=lambda a: a[3])
    if best[0] == lst[0][0]:
        return ""                                   # la carte dediee est deja la premiere : rien a faire
    if mode != "dedie" and on_battery():
        return f"gpu : sur batterie, carte par defaut ({lst[0][1]})"
    os.environ["QT_D3D_ADAPTER_INDEX"] = str(best[0])
    return f"gpu : rendu sur {best[1]} (carte {best[0]})"
