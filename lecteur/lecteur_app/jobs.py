"""Travaux ffmpeg en arriere-plan (threads), sans console, en priorite basse."""
import re
import subprocess
import threading

from . import paths


def run(args, timeout=None):
    """Execute ffmpeg (bloquant) ; renvoie (code, stderr)."""
    exe = paths.ffmpeg_exe()
    if not exe:
        return -1, "ffmpeg absent"
    try:
        p = subprocess.Popen([exe, "-nostdin", "-hide_banner", *args], stdout=subprocess.DEVNULL,
                             stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, creationflags=paths.SUBPROC_FLAGS)
        _tie(p)
        try:
            _, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            _, err = p.communicate()
            return -1, "delai depasse"
        return p.returncode, err.decode("utf-8", "replace")
    except Exception as e:
        return -1, repr(e)


_job = None


def _tie(proc):
    """Lie le processus ffmpeg a la vie de l'appli (job Windows) : si Lecteur s'arrete brutalement,
    Windows arrete aussi ses ffmpeg (sinon ils continuent seuls a calculer les apercus)."""
    global _job
    try:
        import ctypes
        import ctypes.wintypes as w
        k = ctypes.windll.kernel32
        k.CreateJobObjectW.restype = w.HANDLE
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        if _job is None:
            class Basic(ctypes.Structure):
                _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD),
                            ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD),
                            ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

            class Ext(ctypes.Structure):
                _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("pm", ctypes.c_size_t),
                            ("jm", ctypes.c_size_t), ("ppm", ctypes.c_size_t), ("pjm", ctypes.c_size_t)]
            job = k.CreateJobObjectW(None, None)
            info = Ext()
            info.basic.LimitFlags = 0x2000                        # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
            _job = job
        k.AssignProcessToJobObject(_job, int(proc._handle))
    except Exception:
        pass


def popen(args, stdout=False, priority=None):
    """ffmpeg en arriere-plan, sans console. stdout=True : sortie lue par l'appelant (images brutes), erreurs
    jetees ; sinon les messages d'erreur sont lisibles sur stderr. priority : classe de priorite Windows
    (BELOW_NORMAL par defaut)."""
    exe = paths.ffmpeg_exe()
    if not exe:
        return None
    flags = paths.CREATE_NO_WINDOW | (priority or paths.BELOW_NORMAL)
    p = subprocess.Popen([exe, "-nostdin", "-hide_banner", *args],
                         stdout=subprocess.PIPE if stdout else subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL if stdout else subprocess.PIPE, stdin=subprocess.DEVNULL,
                         creationflags=flags)
    _tie(p)
    return p


def background(fn, *a):
    t = threading.Thread(target=fn, args=a, daemon=True)
    t.start()
    return t


_STREAM = re.compile(r"Stream #0:(\d+)(?:\[0x[0-9a-f]+\])?(?:\(([^)]*)\))?: (Video|Audio|Subtitle|Data|Attachment): ([^\s,]+)")


def probe_streams(path):
    """Flux (ordre du conteneur) d apres ffmpeg -i : ([(index, type, langue, codec)], duree ms, pq|hlg|vide, matrice)."""
    code, err = run(["-i", path], timeout=30)
    out = []
    for m in _STREAM.finditer(err):
        out.append((int(m.group(1)), m.group(3), (m.group(2) or "").strip(), m.group(4)))
    dur = None
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", err)
    if m:
        dur = int((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) * 1000)
    from .hdr import matrix_of, transfer_of
    return out, dur, transfer_of(err), matrix_of(err)
