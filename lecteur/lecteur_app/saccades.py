"""Mouchard des petits figements en lecture (toujours actif, tres leger). Ecrit une ligne dans le journal pour chaque
figement de plus de 150 ms pendant une lecture normale (hors pause, saut, ouverture), avec sa cause :
- decodage : VLC n'a livre aucune image (decodeur, horloge du son) ;
- rendu : les images arrivaient mais l'ecran ne s'est pas mis a jour (carte graphique, Windows) ;
- interface : le fil de l'interface etait occupe (pile Python jointe).
Plus la charge du processeur de toute la machine sur la derniere seconde."""
import ctypes
import sys
import threading
import time
import traceback

SEUIL = 0.15


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


def _sys_times():
    i, k, u = _FT(), _FT(), _FT()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return None
    f = lambda t: (t.hi << 32) | t.lo
    return f(i), f(k) + f(u)          # inactif, total (noyau inclut l'inactif)


def install(app, view, player):
    from PySide6.QtCore import Qt, QTimer
    bridge = player.bridge
    beat = [time.perf_counter()]
    drawn = [time.perf_counter()]
    hb = QTimer(app)
    hb.setInterval(30)
    hb.timeout.connect(lambda: beat.__setitem__(0, time.perf_counter()))
    hb.start()
    app._saccades_hb = hb
    view.frameSwapped.connect(lambda: drawn.__setitem__(0, time.perf_counter()), Qt.ConnectionType.DirectConnection)
    main_id = threading.main_thread().ident
    cpu = ["?"]

    def calme():
        return player._state == "playing" and time.perf_counter() > getattr(player, "_quiet_until", 0)

    def pos():
        s = max(0, player._time) // 1000
        return f"{s // 60:02d}:{s % 60:02d}"

    def note(kind, ms, extra=""):
        try:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), f"saccade {kind} {ms:.0f} ms a {pos()} (processeur machine {cpu[0]})"
                  + (" " + extra if extra else ""), flush=True)
        except Exception:
            pass

    def watch():
        prev = _sys_times()
        t_cpu = time.perf_counter()
        gui_open = rend_open = None        # debut d'un figement en cours
        pile = ""
        frames_at = bridge.frames_in
        while True:
            time.sleep(0.03)
            now = time.perf_counter()
            if now - t_cpu > 1.0:
                cur = _sys_times()
                if prev and cur and cur[1] > prev[1]:
                    cpu[0] = f"{100 * (1 - (cur[0] - prev[0]) / (cur[1] - prev[1])):.0f} %"
                prev, t_cpu = cur, now
            ok = calme()
            # fil de l'interface
            late = now - beat[0]
            if late > SEUIL and ok:
                if gui_open is None:
                    gui_open = beat[0]
                    fr = sys._current_frames().get(main_id)
                    pile = " | ".join(s.strip().replace("\n", " ") for s in traceback.format_stack(fr, limit=6)[-4:]) if fr else ""
            elif gui_open is not None:
                if ok:
                    note("interface", (beat[0] - gui_open) * 1000, "pendant : " + pile)
                gui_open = None
            # decodage : trous signales par le pont video
            while bridge.gaps:
                t, g = bridge.gaps.pop(0)
                if ok and t - g > getattr(player, "_quiet_until", 0):
                    note("decodage", g * 1000)
            # rendu : images recues mais ecran pas mis a jour
            got = bridge.frames_in != frames_at
            frames_at = bridge.frames_in
            stale = now - drawn[0]
            if stale > SEUIL and got and ok and late < SEUIL:
                if rend_open is None:
                    rend_open = drawn[0]
            elif rend_open is not None and stale < SEUIL:
                if ok:
                    note("rendu", (drawn[0] - rend_open) * 1000)
                rend_open = None
    threading.Thread(target=watch, daemon=True, name="saccades").start()
