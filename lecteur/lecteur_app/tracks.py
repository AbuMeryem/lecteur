"""Lecture fiable des pistes d'un media libVLC 3.
(La structure de python-vlc pour libvlc_media_track_t est fausse : l'union de pointeurs y est
declaree comme trois champs successifs, ce qui decale langue et description. On la redeclare.)"""
import ctypes
from ctypes import POINTER, Structure, c_char_p, c_int, c_uint, c_uint32, c_void_p


class _Audio(Structure):
    _fields_ = [("channels", c_uint), ("rate", c_uint)]


class _Video(Structure):
    _fields_ = [("height", c_uint), ("width", c_uint), ("sar_num", c_uint), ("sar_den", c_uint),
                ("fr_num", c_uint), ("fr_den", c_uint)]


class _Sub(Structure):
    _fields_ = [("encoding", c_char_p)]


class _Track(Structure):
    _fields_ = [("codec", c_uint32), ("fourcc", c_uint32), ("id", c_int), ("type", c_int), ("profile", c_int),
                ("level", c_int), ("u", c_void_p), ("bitrate", c_uint), ("language", c_char_p),
                ("description", c_char_p)]


AUDIO, VIDEO, TEXT = 0, 1, 2
_fn = {}


def _bind(lib):
    if not _fn:
        g = lib.libvlc_media_tracks_get
        g.argtypes = [c_void_p, POINTER(POINTER(POINTER(_Track)))]
        g.restype = c_uint
        r = lib.libvlc_media_tracks_release
        r.argtypes = [POINTER(POINTER(_Track)), c_uint]
        r.restype = None
        _fn["get"], _fn["rel"] = g, r
    return _fn


def _s(b):
    if not b:
        return ""
    try:
        return b.decode("utf-8", "replace")
    except Exception:
        return ""


def media_tracks(lib, media):
    """Liste de dicts {id, type, codec, language, description, channels, rate, width, height, sar}."""
    f = _bind(lib)
    arr = POINTER(POINTER(_Track))()
    n = f["get"](media._as_parameter_ if hasattr(media, "_as_parameter_") else media, ctypes.byref(arr))
    out = []
    try:
        for i in range(n):
            t = arr[i].contents
            d = {"id": t.id, "type": t.type, "codec": int(t.codec).to_bytes(4, "little").decode("latin-1"),
                 "language": _s(t.language), "description": _s(t.description)}
            if t.u:
                if t.type == AUDIO:
                    a = _Audio.from_address(t.u)
                    d["channels"], d["rate"] = a.channels, a.rate
                elif t.type == VIDEO:
                    v = _Video.from_address(t.u)
                    d["width"], d["height"] = v.width, v.height
                    d["sar"] = (v.sar_num / v.sar_den) if v.sar_num and v.sar_den else 1.0
                    d["fps"] = (v.fr_num / v.fr_den) if v.fr_num and v.fr_den else 0.0
            out.append(d)
    finally:
        if n:
            f["rel"](arr, n)
    return out
