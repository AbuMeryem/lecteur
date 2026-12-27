"""Essai en VRAIE fenetre, sans rien montrer a l'ecran du fondateur : l'appli est lancee sur un bureau Win32
separe (« LecteurEssai »), pilotee par PostMessage (souris, clavier, SetWindowPos, ShowWindow) et capturee
par PrintWindow(PW_RENDERFULLCONTENT). A la fin, seuls les processus lances ici (PID verifies) sont arretes.
D'apres l'outil du coordinateur (bureau_cache.py).

Usage : python -I bureau.py <dossier_sortie> <scenario.json> <exe> [args...]
Scenario : liste d'etapes JSON, coordonnees en pixels CLIENT :
  ["wait", s] ["capture", nom] ["move", x, y] ["click", x, y] ["dbl", x, y] ["key", vk] ["char", "texte"]
  ["wheel", x, y, delta] ["setpos", x, y, w, h] ["show", "max"|"restore"|"min"] ["log", texte]
  ["glide", x0, y0, x1, y1, n]   (mouvement progressif)
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import subprocess
import sys
import time

u = ctypes.windll.user32
g = ctypes.windll.gdi32
k = ctypes.windll.kernel32
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
u.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
u.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]
u.GetDC.argtypes = [w.HWND]
u.GetDC.restype = w.HDC
g.CreateCompatibleDC.restype = w.HDC
g.CreateCompatibleBitmap.restype = w.HBITMAP
g.CreateCompatibleDC.argtypes = [w.HDC]
g.CreateCompatibleBitmap.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
g.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
g.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]
g.DeleteObject.argtypes = [w.HGDIOBJ]
g.DeleteDC.argtypes = [w.HDC]
u.ReleaseDC.argtypes = [w.HWND, w.HDC]

DESK = "LecteurEssai"
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x200, 0x201, 0x202, 0x203
WM_MOUSEWHEEL, WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x20A, 0x100, 0x101, 0x102


class SI(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("lpReserved", w.LPWSTR), ("lpDesktop", w.LPWSTR), ("lpTitle", w.LPWSTR),
                ("dwX", w.DWORD), ("dwY", w.DWORD), ("dwXSize", w.DWORD), ("dwYSize", w.DWORD),
                ("dwXCountChars", w.DWORD), ("dwYCountChars", w.DWORD), ("dwFillAttribute", w.DWORD),
                ("dwFlags", w.DWORD), ("wShowWindow", w.WORD), ("cbReserved2", w.WORD),
                ("lpReserved2", ctypes.c_void_p), ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE),
                ("hStdError", w.HANDLE)]


class PI(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("dwProcessId", w.DWORD), ("dwThreadId", w.DWORD)]


class BIH(ctypes.Structure):
    _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG), ("biPlanes", w.WORD),
                ("biBitCount", w.WORD), ("biCompression", w.DWORD), ("biSizeImage", w.DWORD), ("a", w.LONG),
                ("b", w.LONG), ("c", w.DWORD), ("d", w.DWORD)]


def lp(x, y):
    return (int(y) & 0xFFFF) << 16 | (int(x) & 0xFFFF)


def main():
    out, scen, cmd = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(out, exist_ok=True)
    steps = json.load(open(scen, encoding="utf-8"))
    log = open(os.path.join(out, "bureau.txt"), "w", encoding="utf-8")

    def say(m):
        m = f"{time.time_ns()} {m}"          # horloge murale ns : se recale sur LECTEUR_MESURE_IMAGES
        print(m, flush=True)
        log.write(m + "\n")
        log.flush()

    os.environ.setdefault("LECTEUR_MUET", "1")
    os.environ.setdefault("LECTEUR_INSTANCE", "-essai")   # jamais la fenetre ouverte du fondateur
    hdesk = u.CreateDesktopW(DESK, None, None, 0, 0x10000000, None)
    assert hdesk, "CreateDesktop"
    si = SI()
    si.cb = ctypes.sizeof(SI)
    si.lpDesktop = "winsta0\\" + DESK
    pi = PI()
    ok = k.CreateProcessW(None, ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd)), None, None, False,
                          0x08000000, None, None, ctypes.byref(si), ctypes.byref(pi))
    assert ok, "CreateProcess %d" % k.GetLastError()
    pid = pi.dwProcessId
    say(f"pid {pid}")

    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)

    def windows():
        res = []

        def cb(h, _):
            p = w.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if u.IsWindowVisible(h):
                r = w.RECT()
                u.GetWindowRect(h, ctypes.byref(r))
                res.append((h, r.right - r.left, r.bottom - r.top, p.value))
            return True
        u.EnumDesktopWindows(hdesk, EnumProc(cb), 0)
        return res

    def main_hwnd():
        ws = [x for x in windows() if (x[1] > 100 and x[2] > 80) or u.IsIconic(x[0])]   # reduite : 160x28
        return max(ws, key=lambda x: x[1] * x[2])[0] if ws else None

    t_end = time.time() + 30
    hwnd = None
    while time.time() < t_end and not hwnd:
        time.sleep(0.3)
        hwnd = main_hwnd()
    say(f"fenetre {hwnd}")
    seen_pids = {pid}

    def grab():
        h = main_hwnd() or hwnd
        r = w.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        ww, hh = r.right - r.left, r.bottom - r.top
        hdc = u.GetDC(h)
        mdc = g.CreateCompatibleDC(hdc)
        bmp = g.CreateCompatibleBitmap(hdc, ww, hh)
        g.SelectObject(mdc, bmp)
        res = u.PrintWindow(h, mdc, 2)
        bi = BIH()
        bi.biSize = 40
        bi.biWidth = ww
        bi.biHeight = -hh
        bi.biPlanes = 1
        bi.biBitCount = 32
        buf = ctypes.create_string_buffer(ww * hh * 4)
        g.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
        g.DeleteObject(bmp)
        g.DeleteDC(mdc)
        u.ReleaseDC(h, hdc)
        return buf, ww, hh, res

    def save(buf, ww, hh, name):
        from PySide6.QtGui import QImage
        QImage(buf, ww, hh, ww * 4, QImage.Format.Format_RGB32).copy().save(os.path.join(out, name + ".png"))

    def capture(name):
        buf, ww, hh, res = grab()
        save(buf, ww, hh, name)
        say(f"capture {name} {ww}x{hh} printwindow={res} reduite={bool(u.IsIconic(h))} agrandie={bool(u.IsZoomed(h))} premier_plan={u.GetForegroundWindow() == h}")

    def dwm_state(tag):
        """Etat de la fenetre vu par Windows (le liseré DWM n'apparait pas dans PrintWindow)."""
        h = main_hwnd() or hwnd
        dwm = ctypes.windll.dwmapi
        r, ef, c = w.RECT(), w.RECT(), w.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        u.GetClientRect(h, ctypes.byref(c))
        dwm.DwmGetWindowAttribute(w.HWND(h), 9, ctypes.byref(ef), ctypes.sizeof(ef))      # EXTENDED_FRAME_BOUNDS
        vals = {}
        for name, attr in (("coins", 33), ("bordure", 34), ("epaisseur_bord", 37)):
            v = ctypes.c_uint(0xDEADBEEF)
            hr = dwm.DwmGetWindowAttribute(w.HWND(h), attr, ctypes.byref(v), 4)
            vals[name] = f"{v.value:#x}" if hr == 0 else f"hr={hr & 0xFFFFFFFF:#x}"
        u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
        u.GetWindowLongPtrW.argtypes = [w.HWND, ctypes.c_int]
        st = u.GetWindowLongPtrW(h, -16) & 0xFFFFFFFF
        mon = u.MonitorFromWindow(w.HWND(h), 2)

        class MI(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("m", w.RECT), ("wk", w.RECT), ("f", w.DWORD)]
        mi = MI()
        mi.cb = ctypes.sizeof(MI)
        u.GetMonitorInfoW(w.HANDLE(mon), ctypes.byref(mi))
        rr = lambda q: (q.left, q.top, q.right, q.bottom)
        say(f"dwm {tag} fenetre={rr(r)} client={c.right}x{c.bottom} cadre_visible={rr(ef)} ecran={rr(mi.m)} "
            f"travail={rr(mi.wk)} style={st:#x} popup={bool(st & 0x80000000)} epais={bool(st & 0x40000)} "
            f"legende={bool(st & 0xC00000 == 0xC00000)} {vals}")

    def etat(tag):
        """Fenetre principale telle que Windows la voit, meme cachee (une fenetre cachee n'est pas « visible »)."""
        class WP(ctypes.Structure):
            _fields_ = [("length", w.UINT), ("flags", w.UINT), ("showCmd", w.UINT), ("a", w.POINT), ("b", w.POINT),
                        ("rc", w.RECT)]
        found = []

        def cb(hh, _):
            t = ctypes.create_unicode_buffer(80)       # ce bureau ne contient que l'appli lancee ici
            u.GetWindowTextW(hh, t, 80)                # (le PID differe quand un lanceur Python s'intercale)
            if t.value == "WatchTheHeck":
                found.append(hh)
            return True
        u.EnumDesktopWindows(hdesk, EnumProc(cb), 0)
        if not found:
            say(f"etat {tag} : aucune fenetre")
            return
        hh = found[0]
        r, wp = w.RECT(), WP()
        wp.length = ctypes.sizeof(WP)
        u.GetWindowRect(hh, ctypes.byref(r))
        u.GetWindowPlacement(hh, ctypes.byref(wp))
        say(f"etat {tag} visible={bool(u.IsWindowVisible(hh))} reduite={bool(u.IsIconic(hh))} "
            f"agrandie={bool(u.IsZoomed(hh))} rect={(r.left, r.top, r.right, r.bottom)} showCmd={wp.showCmd} "
            f"flags={wp.flags}")

    def vivant(tag):
        code = w.DWORD(0)
        k.GetExitCodeProcess(w.HANDLE(pi.hProcess), ctypes.byref(code))
        say(f"vivant {tag} : {'oui' if code.value == 259 else 'non, code %d' % code.value}")

    for st in steps:
        op = st[0]
        # etapes qui n'ont pas besoin d'une fenetre visible (apres une fermeture, par exemple)
        if op == "wait":
            time.sleep(st[1])
            continue
        if op == "log":
            say(st[1])
            continue
        if op == "etat":
            etat(st[1])
            continue
        if op == "vivant":
            vivant(st[1])
            continue
        h = main_hwnd() or hwnd
        if h is None:
            say("plus de fenetre")
            break
        if op == "sys":          # comme la barre des taches : WM_SYSCOMMAND (restaurer, reduire, fermer)
            u.PostMessageW(h, 0x0112, {"restore": 0xF120, "min": 0xF020, "close": 0xF060}[st[1]], 0)
        elif op == "wait":
            time.sleep(st[1])
        elif op == "capture":
            capture(st[1])
        elif op == "move":
            u.PostMessageW(h, WM_MOUSEMOVE, 0, lp(st[1], st[2]))
            time.sleep(0.05)
        elif op == "glide":
            x0, y0, x1, y1, n = st[1:6]
            for i in range(n + 1):
                u.PostMessageW(h, WM_MOUSEMOVE, 0, lp(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n))
                time.sleep(0.016)
        elif op in ("click", "dbl"):
            u.PostMessageW(h, WM_MOUSEMOVE, 0, lp(st[1], st[2]))
            time.sleep(0.03)
            u.PostMessageW(h, WM_LBUTTONDOWN, 1, lp(st[1], st[2]))
            u.PostMessageW(h, WM_LBUTTONUP, 0, lp(st[1], st[2]))
            if op == "dbl":
                time.sleep(0.05)
                u.PostMessageW(h, WM_LBUTTONDBLCLK, 1, lp(st[1], st[2]))
                u.PostMessageW(h, WM_LBUTTONUP, 0, lp(st[1], st[2]))
            time.sleep(0.05)
        elif op == "drag":       # ["drag", x0, y0, x1, y1] : bouton enfonce, glisse, relache
            x0, y0, x1, y1 = st[1:5]
            u.PostMessageW(h, WM_MOUSEMOVE, 0, lp(x0, y0))
            time.sleep(0.05)
            u.PostMessageW(h, WM_LBUTTONDOWN, 1, lp(x0, y0))
            for i in range(1, 11):
                u.PostMessageW(h, WM_MOUSEMOVE, 1, lp(x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10))
                time.sleep(0.03)
            u.PostMessageW(h, WM_LBUTTONUP, 0, lp(x1, y1))
            time.sleep(0.3)
        elif op == "key":
            u.PostMessageW(h, WM_KEYDOWN, st[1], 1)
            if len(st) > 2:
                u.PostMessageW(h, WM_CHAR, ord(st[2]), 1)
            u.PostMessageW(h, WM_KEYUP, st[1], 0xC0000001)
            time.sleep(0.05)
        elif op == "wheel":
            r = w.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            u.PostMessageW(h, WM_MOUSEWHEEL, (int(st[3]) & 0xFFFF) << 16, lp(r.left + st[1], r.top + st[2]))
        elif op == "setpos":
            # taille demandee = zone CLIENTE (avec le cadre natif, la barre de titre s'ajoute autour) :
            # les coordonnees des scenarios restent les memes dans les deux cadres
            u.SetWindowPos(h, None, st[1], st[2], st[3], st[4], 0x0004 | 0x0010)   # NOZORDER | NOACTIVATE
            time.sleep(0.3)
            r, c = w.RECT(), w.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            u.GetClientRect(h, ctypes.byref(c))
            dw, dh = (r.right - r.left) - c.right, (r.bottom - r.top) - c.bottom
            if dw or dh:
                u.SetWindowPos(h, None, st[1], st[2], st[3] + dw, st[4] + dh, 0x0004 | 0x0010)
                say(f"cadre natif : +{dw}x{dh}")
        elif op == "show":
            u.ShowWindow(h, {"max": 3, "restore": 9, "min": 6}[st[1]])
        elif op == "log":
            say(st[1])
        elif op == "dwm":
            dwm_state(st[1])
        elif op == "burst":
            # ["burst", nom, n, cle_vk|null] : captures en rafale, aussi vite que PrintWindow le permet ;
            # la touche (optionnelle) part juste apres la 1re image. Instants notes, images ecrites a la fin.
            shots = []
            t0 = time.perf_counter()
            for i in range(st[2]):
                shots.append((time.perf_counter() - t0, grab()))
                if i == 0 and len(st) > 3 and st[3]:
                    if isinstance(st[3], list):        # clic [x, y]
                        u.PostMessageW(h, WM_LBUTTONDOWN, 1, lp(*st[3]))
                        u.PostMessageW(h, WM_LBUTTONUP, 0, lp(*st[3]))
                    else:
                        u.PostMessageW(h, WM_KEYDOWN, st[3], 1)
                        u.PostMessageW(h, WM_KEYUP, st[3], 0xC0000001)
            for i, (t, (buf, ww, hh, _)) in enumerate(shots):
                save(buf, ww, hh, f"{st[1]}-{i:02d}")
            say(f"rafale {st[1]} {len(shots)} images, ms " + " ".join(str(round(t * 1000)) for t, _ in shots))
        for x in windows():
            seen_pids.add(x[3])

    # arret : seulement les processus lances ici (le PID d'origine et ceux de ses fenetres sur CE bureau)
    for p in seen_pids:
        hp = k.OpenProcess(0x0001 | 0x1000, False, p)
        if hp:
            k.TerminateProcess(hp, 0)
            k.CloseHandle(hp)
            say(f"arrete {p}")
    say("fin")


if __name__ == "__main__":
    main()
