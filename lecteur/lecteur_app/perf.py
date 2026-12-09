"""Instrumentation de fluidite (essais uniquement, LECTEUR_PERF=<dossier>). Rien n'est actif sans la variable.

Ecrit dans <dossier> :
- vlc.txt   : une ligne par image VLC  : id t_lock t_unlock t_display  (ns, horloge murale)
              t_unlock - t_lock = copie de l'image par VLC dans notre memoire ; t_display = instant de presentation
- rendu.txt : une ligne par image Qt   : t_sync t_render0 t_render1 t_swap id_video gpu_ms
              id_video = derniere image VLC recue au moment de la synchro (celle que ce rendu affiche)
- cpu.txt   : t charge_processus_% (100 = 1 coeur), une ligne par seconde
Tout est vide toutes les 250 ms (l'appli peut etre tuee net par le bureau d'essai)."""
import os
import time

DIR = os.environ.get("LECTEUR_PERF", "")
ON = bool(DIR)
ns = time.time_ns          # meme horloge que bureau.txt (reperes)

vlc_rows = []        # (id, lock, unlock, display) ; rempli par video.py
_open = {}


def lock(pid):
    _open[pid] = [pid, ns(), 0, 0]


def unlock(pid):
    r = _open.get(pid)
    if r:
        r[2] = ns()


def display(pid):
    r = _open.pop(pid, None)
    if r:
        r[3] = ns()
        vlc_rows.append(r)


def install(view, app, bridge):
    if not ON:
        return None
    from PySide6.QtCore import Qt as _Qt, QTimer
    os.makedirs(DIR, exist_ok=True)
    fv = open(os.path.join(DIR, "vlc.txt"), "w", encoding="ascii", buffering=1)
    fr = open(os.path.join(DIR, "rendu.txt"), "w", encoding="ascii", buffering=1)
    fc = open(os.path.join(DIR, "cpu.txt"), "w", encoding="ascii", buffering=1)
    rows = []
    cur = [0, 0, 0, 0, 0.0]
    gpu_on = os.environ.get("QSG_RHI_PROFILE") == "1"     # horodatage GPU de Qt (QRhi::EnableTimestamps)
    D = _Qt.ConnectionType.DirectConnection

    def sync():
        cur[0] = ns()
        cur[3] = bridge.frames_in

    def r0():
        cur[1] = ns()

    def r1():
        cur[2] = ns()
        if gpu_on:
            try:      # duree GPU de la derniere image terminee (une ou deux images plus tot)
                cur[4] = view.swapChain().currentFrameCommandBuffer().lastCompletedGpuTime() * 1000
            except Exception:
                cur[4] = -1.0

    def swap():
        rows.append((cur[0], cur[1], cur[2], ns(), cur[3], round(cur[4], 3)))
    view.beforeSynchronizing.connect(sync, D)
    view.beforeRendering.connect(r0, D)
    view.afterRendering.connect(r1, D)
    view.frameSwapped.connect(swap, D)
    try:
        import psutil
        proc = psutil.Process()
        proc.cpu_percent(None)
    except Exception:
        proc = None
    tick = [0]

    def flush():
        if vlc_rows:
            chunk = vlc_rows[:]
            del vlc_rows[:len(chunk)]
            fv.write("".join(f"{a} {b} {c} {d}\n" for a, b, c, d in chunk))
        if rows:
            chunk = rows[:]
            del rows[:len(chunk)]
            fr.write("".join(" ".join(str(v) for v in r) + "\n" for r in chunk))
        tick[0] += 1
        if proc is not None and tick[0] % 4 == 0:
            fc.write(f"{ns()} {proc.cpu_percent(None):.1f}\n")
    t = QTimer(app)
    t.setInterval(250)
    t.timeout.connect(flush)
    t.start()
    return t
