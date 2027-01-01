"""Texte incruste dans l'image (cartons de generique, lieu et date, sous-titres graves) : repere en arriere-plan
pour monter nos sous-titres en haut quand ils le recouvriraient.

Pratique des sous-titreurs, recopiee : sous-titres en bas par defaut, en haut quand du texte de l'image (generique,
cartons) occupe le bas (guides Prime Video, Netflix, BBC, DCMP), et en haut pendant TOUT le generique plutot que
d'alterner haut / bas d'un carton a l'autre (guide de sous-titrage de l'universite de Malte ; DCMP : des
sous-titres qui sautent d'une place a l'autre perdent le spectateur).

Analyse : ffmpeg decode la moitie basse de l'image, en gris, 4 images par seconde, en priorite basse ; on garde les
traits clairs et fins (chapeau haut-de-forme morphologique) restes identiques pendant 1 s, on y cherche des lignes
de lettres (au moins 4 formes de la taille d'une lettre posees sur une meme ligne de base), claires (texte blanc ou
jaune). Un decor immobile (clavier, grillage, chemise a carreaux) echoue a l'un de ces tests. Resultat : des
intervalles (debut, fin, rectangle en fraction de l'image), independants de la piste de sous-titres, gardes dans le
cache du fichier. L'analyse court devant la lecture, reprend a la position apres un saut, et s'arrete au changement
de fichier."""
import json
import os
import re
import threading
import time



class _Tard:
    """Module charge a sa premiere utilisation. numpy et psutil ne servent qu'a l'analyse d'une video : les charger
    au lancement coutait 110 ms a chaque ouverture de l'appli, meme pour un son (mesure du 25/12)."""
    def __init__(self, charge):
        self._charge = charge

    def __getattr__(self, nom):          # appele seulement pour un attribut absent d'ici : ceux du module
        return getattr(self._charge(), nom)


def _numpy():
    import numpy
    return numpy


def _psutil():
    import psutil
    return psutil


np = _Tard(_numpy)
psutil = _Tard(_psutil)

from . import jobs, paths

CACHE = "incrustes-v1.json"
FPS = 4                     # images analysees par seconde
STEP_MS = 1000 // FPS
AW = 640                    # largeur d'analyse (pixels)
BAND = 0.5                  # on analyse la moitie basse de l'image
K = 4                       # le texte doit rester identique K images (1 s)
TOPHAT = 35                 # contraste minimal d'un trait clair et fin sur son voisinage
LUM = 140                   # luminosite mediane minimale des traits (texte blanc ou jaune)
MIN_OBS = 2                 # vu sur 2 fenetres d'analyse au moins (texte stable 1,25 s)
FILL_MAX = 0.65             # une lettre est faite de traits : un pave plein (carreau, voyant) n'en est pas une
GAP_MS = 12000              # cartons separes de moins de 12 s : une seule sequence de generique (voir sequences)
PERMANENT_MS = 60000        # present plus d'une minute : logo de chaine, pas un carton
COIN = 0.25                 # coin : le quart gauche ou droit de l'image, la ou se posent les logos de chaine
COIN_MS = 6000              # un carton de generique dure 2 a 5 s
PAD_MS = 300                # marge autour d'une sequence (fondus d'entree et de sortie)
IDLE_PRIORITY = 0x00000040  # IDLE_PRIORITY_CLASS : ffmpeg ne prend que le processeur que personne ne veut


# ---------------------------------------------------------------- decision (pure)
def _iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter)


def without_permanent(intervals, permanent=PERMANENT_MS, gap=30000, presence=0.35):
    """Retire les textes presents plus d'une minute au meme endroit (logo de chaine), meme vus par intermittence :
    un logo clair echappe a l'analyse chaque fois que le fond s'eclaircit derriere lui. Des intervalles au meme
    rectangle (recouvrement de 80 %) separes de moins de 30 s forment un groupe ; il est permanent s'il s'etale
    sur plus d'une minute et que le texte y est vu au moins 35 % du temps. Les cartons d'un generique changent
    de texte, donc de largeur, et ne durent que quelques secondes : ils ne forment pas de tels groupes."""
    groups = []
    for iv in sorted((list(i) for i in intervals), key=lambda i: i[0]):
        for g in groups:
            if iv[0] - g[1] <= gap and _iou(g[2], iv[2:]) >= 0.8:
                g[1] = max(g[1], iv[1])
                g[3].append(iv)
                g[4] += iv[1] - iv[0]
                break
        else:
            groups.append([iv[0], iv[1], iv[2:], [iv], iv[1] - iv[0]])
    return [iv for g in groups if not (g[1] - g[0] > permanent and g[4] >= presence * (g[1] - g[0])) for iv in g[3]]


def sequences(intervals, gap=GAP_MS, permanent=PERMANENT_MS, en_cours=()):
    """Regroupe les intervalles en sequences : des cartons separes de moins de `gap` ms forment un seul generique
    (mesure sur l'episode de reference : jusqu'a 11,3 s entre deux cartons du meme generique). Les textes presents
    plus d'une minute (logo de chaine) sont ignores. -> [[debut, fin, [rectangles]]]
    en_cours : textes dont l'analyse n'a pas encore vu la fin. Range dans un coin et la depuis plus de COIN_MS, un tel
    texte est tenu pour un logo : la minute qui le prouve n'est pas encore analysee, et d'ici la il faisait monter les
    premieres repliques pour rien (31/12). S'il s'efface avant la minute, il redevient un carton ordinaire."""
    logos = [i for i in en_cours if i[1] - i[0] >= COIN_MS and (i[2] >= 1 - COIN or i[4] <= COIN)]
    ivs = sorted(without_permanent([i for i in intervals if i not in logos], permanent), key=lambda i: i[0])
    out = []
    for s, e, x0, y0, x1, y1 in ivs:
        box = [x0, y0, x1, y1]
        if out and s - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], e)
            if box not in out[-1][2]:
                out[-1][2].append(box)
        else:
            out.append([s, e, [box]])
    return out


def zones_for(intervals, a_ms, b_ms, en_cours=()):
    """Rectangles de texte incruste a eviter pour une replique affichee de a_ms a b_ms : tous ceux des sequences
    qu'elle touche (meme decision pour toutes les repliques d'un generique : pas de va-et-vient)."""
    out = []
    for s, e, boxes in sequences(intervals + list(en_cours), en_cours=[list(i) for i in en_cours]):
        if s - PAD_MS < b_ms and a_ms < e + PAD_MS:
            out += [b for b in boxes if b not in out]
    return out


def touche(zones, x0, y0, x1, y1, marge=0.005):
    """Vrai si une zone (fractions de l'image) recouvre le rectangle du sous-titre (memes unites ; peut deborder
    de l'image, ex. sous-titre dans la bande noire d'un film 2,39:1). Deux bords qui se frolent a moins d'un
    demi-pour-cent de la hauteur (5 px en 1080p) ne se recouvrent pas : le haut des lettres du sous-titre est
    vide a cet endroit."""
    for z in zones or []:
        if z[0] < x1 and x0 < z[2] and z[1] < y1 - marge and y0 + marge < z[3]:
            return True
    return False


# ---------------------------------------------------------------- detection (pure)
def _minmax(a, k, axis, fn):
    r = k // 2
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r, r)
    p = np.pad(a, pad, mode="edge")
    n = a.shape[axis]
    out = None
    for d in range(k):
        s = p[d:d + n] if axis == 0 else p[:, d:d + n]
        out = s.copy() if out is None else fn(out, s, out=out)
    return out


def bright_strokes(g):
    """Traits clairs plus fins que 5 px (chapeau haut-de-forme : image - ouverture 5x5) bien contrastes."""
    op = _minmax(_minmax(g, 5, 0, np.minimum), 5, 1, np.minimum)
    op = _minmax(_minmax(op, 5, 0, np.maximum), 5, 1, np.maximum)
    return (g.astype(np.int16) - op) > TOPHAT


def components(m, max_runs=4000):
    """Composantes 8-connexes d'un masque, par segments horizontaux : [[y0, x0, y1, x1, pixels]]."""
    h, w = m.shape
    pad = np.zeros((h, w + 2), np.int8)
    pad[:, 1:-1] = m
    d = np.diff(pad, axis=1)
    ys, xs = np.nonzero(d == 1)
    _, xe = np.nonzero(d == -1)
    n = len(ys)
    if n == 0 or n > max_runs:          # decor tres charge : rien de lisible a y chercher
        return []
    xs, xe, ys = xs.tolist(), (xe - 1).tolist(), ys.tolist()
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    rows = {}
    for i, r in enumerate(ys):
        rows.setdefault(r, []).append(i)
    for r, idx in rows.items():
        prev = rows.get(r - 1)
        if not prev:
            continue
        j = 0
        for i in idx:
            s, e = xs[i], xe[i]
            while j < len(prev) and xe[prev[j]] < s - 1:
                j += 1
            k = j
            while k < len(prev) and xs[prev[k]] <= e + 1:
                a, b = find(i), find(prev[k])
                if a != b:
                    parent[a] = b
                k += 1
    comps = {}
    for i in range(n):
        r = find(i)
        c = comps.get(r)
        if c is None:
            comps[r] = [ys[i], xs[i], ys[i] + 1, xe[i] + 1, xe[i] - xs[i] + 1]
        else:
            c[0] = min(c[0], ys[i])
            c[1] = min(c[1], xs[i])
            c[2] = max(c[2], ys[i] + 1)
            c[3] = max(c[3], xe[i] + 1)
            c[4] += xe[i] - xs[i] + 1
    return list(comps.values())


def text_lines(m, g):
    """Lignes de lettres dans le masque des traits stables : >= 4 formes de taille de lettre (8 a 40 px de haut a
    640 px de large, soit 1,25 a 6 % de la largeur de l'image) sur une meme ligne de base, espacees comme des
    lettres. En dessous de 8 px, les touches d'un clavier eclaire ou une rangee de voyants (5 a 6 px, mesure) se
    confondent avec des minuscules : on prefere ne pas voir un texte minuscule que monter les sous-titres a tort.
    -> [(y0, x0, y1, x1, n, lum, plein)]"""
    if m.sum() < 30:
        return []
    cs = [c for c in components(m) if 8 <= c[2] - c[0] <= 40 and c[3] - c[1] <= 2.2 * (c[2] - c[0]) + 2 and c[4] >= 6]
    cs.sort(key=lambda c: c[1])
    used = [False] * len(cs)
    out = []
    for i, c in enumerate(cs):
        if used[i]:
            continue
        line = [c]
        used[i] = True
        h = c[2] - c[0]
        for j in range(i + 1, len(cs)):
            d = cs[j]
            if used[j]:
                continue
            if d[1] - line[-1][3] > 2.5 * h:
                break
            hd = d[2] - d[0]
            # ligne de base de la PREMIERE lettre : une rangee en biais (touches de clavier, voyants vus en
            # perspective) derive de lettre en lettre et ne forme pas une ligne de texte
            if abs(d[2] - c[2]) <= max(2, 0.15 * h) and 0.5 <= hd / h <= 2.0:
                line.append(d)
                used[j] = True
        if len(line) < 4:
            continue
        # des lettres d'une meme police : au moins 4 de meme hauteur (capitales, ou minuscules sans hampe) a 15 %
        # pres ; les amas de touches ou de voyants d'un decor ont des hauteurs quelconques
        hs = sorted(l[2] - l[0] for l in line)
        hm = hs[len(hs) // 2]
        if sum(1 for v in hs if abs(v - hm) <= max(1, 0.15 * hm)) < 4:
            continue
        y0, x0 = min(l[0] for l in line), min(l[1] for l in line)
        y1, x1 = max(l[2] for l in line), max(l[3] for l in line)
        if x1 - x0 < 2 * (y1 - y0):                 # 4 chiffres ou 4 capitales : 2,2 a 2,6 hauteurs
            continue
        lum = float(np.median(g[y0:y1, x0:x1][m[y0:y1, x0:x1]]))
        fill = float(np.median([l[4] / ((l[2] - l[0]) * (l[3] - l[1])) for l in line]))
        out.append((y0, x0, y1, x1, len(line), lum, fill))
    return out


class Detector:
    """Recoit les images de la bande basse (gris, ah x AW) une par une, a STEP_MS d'intervalle depuis t0_ms ;
    produit des intervalles [debut ms, fin ms, x0, y0, x1, y1] en fractions de l'image entiere."""

    def __init__(self, ah, t0_ms=0, aw=AW):
        self.ah, self.aw, self.t0 = ah, aw, t0_ms
        self.buf = []
        self.i = 0
        self.open = []
        self.done = []

    def _t(self, i):
        return self.t0 + i * STEP_MS

    def feed(self, g):
        self.buf.append(bright_strokes(g))
        if len(self.buf) > K:
            self.buf.pop(0)
        i = self.i
        self.i += 1
        if len(self.buf) < K:
            return
        m = np.logical_and.reduce(self.buf)
        for L in text_lines(m, g):
            hit = None
            for o in self.open:
                if not (L[2] <= o["y0"] or L[0] >= o["y1"] or L[3] <= o["x0"] or L[1] >= o["x1"]):
                    hit = o
                    break
            if hit is None:
                hit = {"a": i - (K - 1), "y0": L[0], "x0": L[1], "y1": L[2], "x1": L[3], "lum": [], "fill": []}
                self.open.append(hit)
            hit["b"] = i
            hit["y0"], hit["x0"] = min(hit["y0"], L[0]), min(hit["x0"], L[1])
            hit["y1"], hit["x1"] = max(hit["y1"], L[2]), max(hit["x1"], L[3])
            hit["lum"].append(L[5])
            hit["fill"].append(L[6])
        keep = []
        for o in self.open:
            if i - o["b"] <= 1:
                keep.append(o)
            else:
                self._close(o)
        self.open = keep

    def _interval(self, o):
        if len(o["lum"]) < MIN_OBS or np.median(o["lum"]) < LUM or np.median(o["fill"]) > FILL_MAX:
            return None
        return [self._t(o["a"]), self._t(o["b"]) + STEP_MS, round(o["x0"] / self.aw, 4),
                round(BAND + o["y0"] / self.ah * (1 - BAND), 4), round(o["x1"] / self.aw, 4),
                round(BAND + o["y1"] / self.ah * (1 - BAND), 4)]

    def _close(self, o):
        iv = self._interval(o)
        if iv:
            self.done.append(iv)

    def live(self):
        """Textes encore a l'ecran a la derniere image recue (deja valides)."""
        return [iv for iv in (self._interval(o) for o in self.open) if iv]

    def flush(self):
        for o in self.open:
            self._close(o)
        self.open = []

    def take(self):
        d, self.done = self.done, []
        return d

    def known_until(self):
        """Instant jusqu'ou la presence du texte est etablie (il faut K images pour valider un instant)."""
        return self._t(self.i - K) if self.i >= K else self.t0


def merge(intervals, new, tol=500):
    """Ajoute les intervalles `new` ; fusionne ceux qui se touchent dans le temps et se recouvrent a l'image
    (meme carton vu par deux passages d'analyse)."""
    out = [list(i) for i in intervals]
    for n in new:
        n = list(n)
        for o in out:
            if n[0] <= o[1] + tol and o[0] <= n[1] + tol and touche([o[2:]], *n[2:]):
                o[0], o[1] = min(o[0], n[0]), max(o[1], n[1])
                o[2], o[3], o[4], o[5] = min(o[2], n[2]), min(o[3], n[3]), max(o[4], n[4]), max(o[5], n[5])
                break
        else:
            out.append(n)
    out.sort(key=lambda i: i[0])
    return out


def _add_range(ranges, a, b):
    if b <= a:
        return ranges
    rs = sorted(ranges + [[a, b]])
    out = []
    for r in rs:
        if out and r[0] <= out[-1][1] + 1:
            out[-1][1] = max(out[-1][1], r[1])
        else:
            out.append(list(r))
    return out


_VIDEO = re.compile(r"Stream #\d+:\d+[^\n]*?: Video: ([^\n]*)")
_SIZE = re.compile(r"[ ,](\d{2,5})x(\d{2,5})\b")
_SAR = re.compile(r"SAR (\d+):(\d+)")


def probe(path, alive=None):
    """(largeur, hauteur, rapport des pixels, duree ms) de la premiere piste video, d'apres ffmpeg."""
    err = jobs.describe(path, alive)
    dur = None
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", err)
    if m:
        dur = int((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) * 1000)
    for v in _VIDEO.finditer(err):
        line = v.group(1)
        if "attached pic" in line:
            continue
        s = _SIZE.search(line)
        if not s:
            continue
        sar = _SAR.search(line)
        r = int(sar.group(1)) / int(sar.group(2)) if sar and int(sar.group(2)) and int(sar.group(1)) else 1.0
        return int(s.group(1)), int(s.group(2)), r, dur
    return None


# ---------------------------------------------------------------- analyse en arriere-plan
def _cpu(ps, last):
    """Temps processeur cumule d'un processus (le dernier releve si il vient de se terminer)."""
    try:
        t = ps.cpu_times()
        return t.user + t.system
    except Exception:
        return last


class Analyse:
    """Une analyse a la fois, devant la position de lecture. Thread-safe : la lecture interroge zones()."""

    def __init__(self):
        self._lock = threading.Lock()
        self._gen = 0
        self._proc = None
        self._path = ""
        self._ivs = []
        self._live = []
        self._seen = []
        self._dur = 0
        self._focus = 0
        self._run = None            # (debut, position courante) du passage ffmpeg en cours
        self._jump = False
        self.ffmpeg_runs = 0        # passages ffmpeg lances pour le fichier courant (0 si le cache suffit)
        self.stats = {}             # duree, processeur, images (dernier fichier analyse en entier)

    # ---- interrogation (fil de l'interface)
    def zones(self, a_ms, b_ms):
        with self._lock:
            try:
                return zones_for(self._ivs, a_ms, b_ms, self._live)
            except Exception:                   # jamais d'erreur dans la boucle de lecture : au pire, en bas
                return []

    def intervals(self):
        with self._lock:
            return [list(i) for i in self._ivs]

    def covered(self, a_ms, b_ms):
        with self._lock:
            return any(r[0] <= a_ms and b_ms <= r[1] for r in self._seen)

    def proc_alive(self):
        p = self._proc
        return p is not None and p.poll() is None

    # ---- pilotage
    def start(self, path, position_ms=0):
        self.cancel()
        gen = self._gen
        with self._lock:
            self._path, self._ivs, self._live, self._seen = path, [], [], []
            self._dur, self._focus = 0, max(0, int(position_ms))
        self.ffmpeg_runs = 0
        if os.environ.get("LECTEUR_INCRUSTES") == "0":       # reglage (README) : pas d'analyse
            return
        jobs.background(self._work, path, gen)

    def focus(self, ms):
        """Saut dans la timeline : l'analyse reprend a cette position si elle n'y est pas deja."""
        self._focus = max(0, int(ms))
        run = self._run
        if run is None or self.covered(self._focus, self._focus + 1000):
            return
        if not (run[0] - 1000 <= self._focus <= run[1] + 30000):
            self._jump = True
            p = self._proc
            if p is not None and p.poll() is None:
                try:
                    p.kill()
                except Exception:
                    pass

    def cancel(self):
        self._gen += 1
        p = self._proc
        self._proc = None
        self._run = None
        if p is not None and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass

    # ---- travail (fil d'arriere-plan)
    def _cache_file(self, path):
        return os.path.join(paths.media_cache(path), CACHE)

    def _load(self, path):
        """Cache du fichier, verifie (un cache abime est ignore : on reanalyse)."""
        try:
            with open(self._cache_file(path), encoding="utf-8") as f:
                d = json.load(f)
            seen = [[int(r[0]), int(r[1])] for r in d.get("vu", [])]
            ivs = [[int(i[0]), int(i[1])] + [float(v) for v in i[2:6]] for i in d.get("textes", []) if len(i) == 6]
            stats = d.get("stats", {})
            return seen, ivs, int(d.get("duree", 0)), stats if isinstance(stats, dict) else {}
        except Exception:
            return None

    def _save(self, path, gen):
        with self._lock:
            if gen != self._gen:                 # changement de fichier entre-temps : rien a ecrire ici
                return
            d = {"vu": self._seen, "textes": merge(self._ivs, self._live), "duree": self._dur, "stats": self.stats}
        f = self._cache_file(path)
        try:
            with open(f + ".part", "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            os.replace(f + ".part", f)
        except Exception:
            pass

    def _next_start(self):
        """Premiere position non analysee a partir de la position de lecture, sinon depuis le debut."""
        with self._lock:
            seen, dur = self._seen, self._dur
        for origin in (self._focus, 0):
            t = origin
            for r in seen:
                if r[0] <= t < r[1]:
                    t = r[1]
            if t < dur - STEP_MS:
                end = min([r[0] for r in seen if r[0] > t] + [dur])
                return t, end
        return None

    def _work(self, path, gen):
        cached = self._load(path)
        if cached:
            with self._lock:
                if gen != self._gen:
                    return
                self._seen, self._ivs, self._dur = cached[0], cached[1], cached[2]
                self.stats = cached[3]
        info = probe(path, lambda: gen == self._gen) if not (cached and self._dur and self._fully_seen()) else None
        if gen != self._gen:
            return
        if info is None:
            return
        w, h, sar, dur = info
        with self._lock:
            self._dur = dur or self._dur
        if not self._dur:
            return
        ah = max(16, int(round(AW * h * (1 - BAND) / (w * sar) / 2)) * 2)
        t_start, cpu = time.perf_counter(), 0.0
        frames = 0
        while gen == self._gen:
            nxt = self._next_start()
            if nxt is None:
                break
            a, b = nxt
            n, c = self._pass(path, gen, a, b, ah)
            frames += n
            cpu += c
        if gen == self._gen and self._fully_seen():
            if self.ffmpeg_runs:
                self.stats = {"duree_s": round(time.perf_counter() - t_start, 1), "processeur_s": round(cpu, 1),
                              "images": frames, "video_s": round(self._dur / 1000), "bande": [AW, ah]}
            self._save(path, gen)

    def _fully_seen(self):
        with self._lock:
            return any(r[0] <= 0 and r[1] >= self._dur - STEP_MS for r in self._seen)

    def _pass(self, path, gen, a, b, ah):
        """Un passage ffmpeg de a a b (ms), commence 0,75 s plus tot pour remplir la fenetre de stabilite.
        -> (images analysees, secondes de processeur de ffmpeg)."""
        s0 = max(0, a - (K - 1) * STEP_MS)
        vf = f"fps={FPS},crop=iw:ih*{1 - BAND}:0:ih*{BAND},scale={AW}:{ah}:flags=area,format=gray"
        # decodage logiciel, 2 fils au plus. Le decodage par la carte graphique (d3d11va) allait 2 fois plus vite en 4K,
        # mais rendait par moments, pendant la lecture, des images ou plus rien n'etait reperable (1 essai sur 3) : ecarte
        args = ["-v", "error", "-threads", "2", "-filter_threads", "1", "-skip_loop_filter", "all",
                "-ss", f"{s0 / 1000:.3f}", "-t", f"{(b - s0) / 1000 + 0.5:.3f}",
                "-i", path, "-an", "-sn", "-dn", "-vf", vf, "-f", "rawvideo", "-"]
        p = jobs.popen(args, stdout=True, priority=IDLE_PRIORITY)
        if p is None:                                         # pas de ffmpeg : rien ne sera jamais analyse
            with self._lock:
                self._seen = _add_range(self._seen, a, b)
            return 0, 0.0
        self._proc = p
        self._jump = False
        self.ffmpeg_runs += 1
        self._run = (a, a)
        try:
            ps = psutil.Process(p.pid)
        except Exception:
            ps = None
        cpu = 0.0
        det = Detector(ah, s0)
        size = AW * ah
        buf = bytearray(size)
        view = memoryview(buf)
        n = 0
        eof = False
        last_commit = last_save = time.perf_counter()
        try:
            while gen == self._gen and not self._jump:
                got = 0
                while got < size:
                    r = p.stdout.readinto(view[got:])
                    if not r:
                        break
                    got += r
                if got < size:
                    eof = True
                    break
                det.feed(np.frombuffer(buf, np.uint8).reshape(ah, AW))
                n += 1
                self._run = (a, det.known_until())
                now = time.perf_counter()
                if now - last_commit > 0.5:
                    last_commit = now
                    cpu = _cpu(ps, cpu)
                    self._commit(det, a, det.known_until(), gen)
                    if now - last_save > 20:
                        last_save = now
                        self._save(path, gen)
        except Exception:
            pass
        cpu = _cpu(ps, cpu)
        try:
            if p.poll() is None:
                p.kill()
            p.wait(timeout=5)
        except Exception:
            pass
        self._run = None
        if gen != self._gen:
            return n, cpu
        jumped, self._jump = self._jump, False
        failed = not jumped and p.returncode not in (0, None)        # ffmpeg arrete en route (fichier abime...)
        det.flush()
        if jumped:                                            # saut dans la timeline : ce qui a ete analyse
            upto = det.known_until()
        elif failed:                                          # ce qui a ete lu ; rien du tout : on saute 1 minute
            upto = det.known_until()
            if upto <= a + STEP_MS:
                upto = min(b, a + 60000)
        else:                                                 # fin du segment (ou du fichier, parfois plus tot)
            upto = b
        self._commit(det, a, upto, gen, final=True)
        return n, cpu

    def _commit(self, det, a, upto, gen, final=False):
        new = det.take()
        live = [] if final else det.live()
        with self._lock:
            if gen != self._gen:
                return
            self._ivs = merge(self._ivs, new)
            self._live = live
            self._seen = _add_range(self._seen, a, upto)
