"""Bibliotheque : les dossiers du fondateur ranges en series (saisons, episodes) et films.

Modele : Infuse / app Apple TV. Les fichiers « Serie.S01E02... » sont regroupes par serie ; tout le reste
est un film. Affiche, titres et resumes des episodes viennent de TVmaze (gratuit, sans compte ni cle),
gardes en cache : hors ligne, la bibliotheque reste complete, seulement sans affiches neuves.
Le suivi « deja vu » vient de l'historique de lecture (library.py)."""
import html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot

from . import jobs, paths

EXTS = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".webm", ".flv", ".ts", ".m2ts", ".mts", ".mpg", ".mpeg"}
MIN_SIZE = 30 * 1024 * 1024          # en dessous : extrait, message audio WhatsApp... pas un film
DEFAULT_DIRS = [r"D:\Videos"]
META_MAX_AGE = 14 * 24 * 3600         # fiches TVmaze rafraichies toutes les deux semaines
UA = "WatchTheHeck/1.1"

_EP = re.compile(r"^(?P<show>.*?)[ ._\-\[]*(?:[Ss](?P<s>\d{1,2})[ ._\-]?[Ee](?P<e>\d{1,3})|(?P<s2>\d{1,2})x(?P<e2>\d{2,3}))(?!\d)")
_YEAR = re.compile(r"(?:^|[ .(\[_-])((?:19|20)\d{2})(?:$|[ .)\]_-])")


def _clean(s):
    s = re.sub(r"[._]+", " ", s).strip(" -[]()")
    return re.sub(r"\s+", " ", s)


def _key(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _strip_html(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _url(p):
    return QUrl.fromLocalFile(p).toString() if p and os.path.isfile(p) else ""


def parse(path):
    """('episode', serie, saison, episode) ou ('film', titre, annee)."""
    stem = os.path.splitext(os.path.basename(path))[0]
    m = _EP.match(stem)
    if m:
        show = _clean(m.group("show") or "")
        if not show:                                   # « S01E02.mkv » range dans « The Mentalist/Saison 1 »
            d = os.path.dirname(path)
            while d and re.match(r"(?i)^(saison|season|s)\s*\d+$", os.path.basename(d)):
                d = os.path.dirname(d)
            show = _clean(os.path.basename(d))
        s, e = (m.group("s"), m.group("e")) if m.group("s") else (m.group("s2"), m.group("e2"))
        show = re.sub(r"\s+((?:19|20)\d{2})$", r" (\1)", show)   # « Doctor Who 2005 » -> « Doctor Who (2005) »
        return ("episode", show, int(s), int(e))
    from .titres import titre
    y = _YEAR.search(stem.replace(".", " "))
    t = re.sub(r"[\s(\[]*(?:19|20)\d{2}[)\]]?$", "", titre(path)).strip(" -") or titre(path)
    return ("film", t, int(y.group(1)) if y else 0)


class MediaLib(QObject):
    changed = Signal()

    def __init__(self, settings, library):
        super().__init__()
        self.settings, self.library = settings, library
        self._shows, self._films = {}, []
        self._lock = threading.Lock()
        self._scanning = False
        self._meta_busy = set()
        self._thumb_busy = False
        self._vitrine_busy = set()
        self._still_failed = set()
        self.meta_dir = os.path.join(paths.cache_dir(), "biblio")
        os.makedirs(self.meta_dir, exist_ok=True)
        library.changed.connect(self.changed)        # « deja vu » a jour des qu'on a regarde

    # ---------- dossiers ----------
    def folders(self):
        f = self.settings.get("dossiers")
        if f is None:
            f = [d for d in DEFAULT_DIRS if os.path.isdir(d)]
        return f

    @Property("QVariantList", notify=changed)
    def folderList(self):
        return list(self.folders())

    @Slot(str)
    def addFolder(self, url):
        p = QUrl(url).toLocalFile() if url.startswith("file:") else url
        p = os.path.normpath(p)
        f = list(self.folders())
        if os.path.isdir(p) and all(os.path.normcase(p) != os.path.normcase(x) for x in f):
            f.append(p)
            self.settings.set("dossiers", f)
            self.refresh()

    @Slot(str)
    def removeFolder(self, p):
        f = [x for x in self.folders() if os.path.normcase(x) != os.path.normcase(p)]
        self.settings.set("dossiers", f)
        self.refresh()

    # ---------- analyse des dossiers ----------
    @Slot()
    def refresh(self):
        if self._scanning:
            return
        self._scanning = True
        jobs.background(self._scan)

    def _scan(self):
        try:
            shows, films = {}, []
            for root in self.folders():
                for d, subs, files in os.walk(root):
                    subs[:] = [s for s in subs if not s.startswith(".") and s.lower() not in ("sample", "samples", "extras")]
                    for n in files:
                        p = os.path.join(d, n)
                        if os.path.splitext(n)[1].lower() not in EXTS:
                            continue
                        try:
                            if os.path.getsize(p) < MIN_SIZE:
                                continue
                        except OSError:
                            continue
                        info = parse(p)
                        if info[0] == "episode":
                            _, show, s, e = info
                            sh = shows.setdefault(_key(show), {"name": show, "eps": {}})
                            sh["eps"].setdefault((s, e), p)
                        else:
                            films.append({"path": p, "title": info[1], "year": info[2]})
            films.sort(key=lambda f: f["title"].lower())
            with self._lock:
                self._shows, self._films = shows, films
            self.changed.emit()
            self._ensure_film_thumbs()
            for k, sh in list(shows.items()):
                self._ensure_meta(k, sh["name"])
            self._ensure_durations([p for sh in shows.values() for p in sh["eps"].values()] + [f["path"] for f in films])
        finally:
            self._scanning = False

    # ---------- fiches TVmaze (affiche, titres, resumes) ----------
    def _meta_path(self, k):
        return os.path.join(self.meta_dir, k + ".json")

    def _meta(self, k):
        try:
            with open(self._meta_path(k), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _get(self, url, timeout=15):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def _download(self, url, dest):
        if not url or os.path.isfile(dest):
            return dest if os.path.isfile(dest) else ""
        try:
            data = self._get(url)
            tmp = dest + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            return dest
        except Exception:
            return ""

    def _ensure_meta(self, k, name):
        m = self._meta(k)
        if m and time.time() - m.get("fetched", 0) < META_MAX_AGE:
            return
        if k in self._meta_busy or os.environ.get("LECTEUR_HORS_LIGNE") == "1":
            return
        self._meta_busy.add(k)
        try:
            q = urllib.parse.quote(re.sub(r"\s*\((\d{4})\)$", "", name))
            show = json.loads(self._get(f"https://api.tvmaze.com/singlesearch/shows?q={q}&embed=episodes"))
            img = (show.get("image") or {})
            d = os.path.join(self.meta_dir, k)
            os.makedirs(d, exist_ok=True)
            poster = self._download(img.get("original") or img.get("medium"), os.path.join(d, "affiche.jpg"))
            eps = {}
            for e in (show.get("_embedded") or {}).get("episodes", []):
                if e.get("season") is None or e.get("number") is None:
                    continue
                eps[f"{e['season']}x{e['number']}"] = {
                    "title": e.get("name") or "", "summary": _strip_html(e.get("summary")),
                    "runtime": e.get("runtime") or show.get("runtime") or 0,
                    "image": ((e.get("image") or {}).get("medium") or ""), "aired": e.get("airdate") or ""}
            meta = {"fetched": time.time(), "id": show.get("id"), "name": show.get("name") or name,
                    "summary": _strip_html(show.get("summary")), "year": (show.get("premiered") or "")[:4],
                    "genres": show.get("genres") or [], "poster": poster, "eps": eps}
            with open(self._meta_path(k), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
            self.changed.emit()
            # vignettes d'episodes : petites (250 px), chargees ensuite, sans bloquer
            for key, e in eps.items():
                if e["image"]:
                    self._download(e["image"], os.path.join(d, "ep" + key + ".jpg"))
            self.changed.emit()
        except Exception:
            pass                                            # hors ligne / introuvable : on garde les noms de fichiers
        finally:
            self._meta_busy.discard(k)

    # ---------- vignettes de films (image prise dans le film) ----------
    def _film_thumb(self, path):
        return os.path.join(paths.media_cache(path), "biblio.jpg")

    def _ensure_film_thumbs(self):
        if self._thumb_busy:
            return
        self._thumb_busy = True
        try:
            for f in list(self._films):
                out = self._film_thumb(f["path"])
                if os.path.isfile(out):
                    continue
                for t in ("600", "120", "5"):
                    code, _ = jobs.run(["-v", "error", "-y", "-ss", t, "-i", f["path"], "-frames:v", "1",
                                        "-vf", "scale=640:-2", "-q:v", "3", out], timeout=60)
                    if code == 0 and os.path.isfile(out):
                        break
                self.changed.emit()
        finally:
            self._thumb_busy = False

    # ---------- vraies durees (lues dans les fichiers, gardees en cache) ----------
    def _dur_path(self):
        return os.path.join(self.meta_dir, "durees.json")

    def _durations(self):
        if not hasattr(self, "_dur"):
            try:
                with open(self._dur_path(), encoding="utf-8") as f:
                    self._dur = json.load(f)
            except Exception:
                self._dur = {}
        return self._dur

    def _sig(self, p):
        try:
            st = os.stat(p)
            return f"{st.st_size}|{int(st.st_mtime)}"
        except OSError:
            return ""

    def _file_ms(self, p):
        d = self._durations().get(os.path.normcase(p))
        return d[1] if d and d[0] == self._sig(p) else 0

    def _ensure_durations(self, files):
        todo = [p for p in files if not self._file_ms(p)]
        n = 0
        for p in todo:
            try:
                _, ms, _, _ = jobs.probe_streams(p)
            except Exception:
                ms = None
            if ms:
                self._durations()[os.path.normcase(p)] = [self._sig(p), ms]
                n += 1
                if n % 25 == 0:
                    self._save_durations()
        if n:
            self._save_durations()

    def _save_durations(self):
        try:
            tmp = self._dur_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._dur, f)
            os.replace(tmp, self._dur_path())
        except Exception:
            pass
        self.changed.emit()

    # ---------- suivi de lecture ----------
    def _progress(self, path):
        from .library import RESUME_MIN_MS
        it = self.library._find(path)
        if not it:
            return 0.0, False, 0
        dur, pos = it.get("duration", 0), it.get("position", 0)
        fin = bool(it.get("finished"))
        # meme seuil que « Reprendre » (2 min) : Expendables 3 ouvert 23 s n'a pas de barre (12/12)
        return ((pos / dur) if dur and pos >= self.IN_PROGRESS_MIN_MS else 0.0), fin, dur

    # ---------- expose a QML ----------
    @Property("QVariantList", notify=changed)
    def shows(self):
        out = []
        with self._lock:
            items = list(self._shows.items())
        idx = {os.path.normcase(it.get("path", "")): it for it in self.library.items}
        for k, sh in items:
            m = self._meta(k) or {}
            seasons = sorted({s for s, _ in sh["eps"]})
            # « S2, É23 à suivre » : l'episode entame, sinon celui qui suit le dernier vu
            nxt, last = "", None
            for se, p in sh["eps"].items():
                it = idx.get(os.path.normcase(p))
                if it and it.get("last") and (last is None or it["last"] > last[0]):
                    last = (it["last"], se, bool(it.get("finished")), it.get("position", 0))
            if last:
                _, se, fin, pos = last
                later = sorted(x for x in sh["eps"] if x > se)
                if not fin and pos < self.IN_PROGRESS_MIN_MS:      # ouvert a peine : « a suivre », pas « en cours »
                    nxt = f"S{se[0]}, É{se[1]} à suivre"
                elif not fin:
                    nxt = f"S{se[0]}, É{se[1]} en cours"
                elif later:
                    nxt = f"S{later[0][0]}, É{later[0][1]} à suivre"
            out.append({"key": k, "name": m.get("name") or sh["name"], "poster": _url(m.get("poster", "")),
                        "logo": self._logo("tv", re.sub(r"\s*\((\d{4})\)$", "", sh["name"]), None),
                        "year": m.get("year", ""), "seasons": len(seasons), "episodes": len(sh["eps"]), "next": nxt})
        out.sort(key=lambda x: x["name"].lower())
        return out

    @Property("QVariantList", notify=changed)
    def films(self):
        with self._lock:
            films = list(self._films)
        out = []
        for f in films:
            prog, fin, dur = self._progress(f["path"])
            out.append({"path": f["path"], "title": f["title"], "year": f["year"] or "",
                        "logo": self._logo("movie", f["title"], f["year"]),
                        "thumb": _url(self._film_thumb(f["path"])), "progress": prog, "finished": fin,
                        "duration": dur or self._file_ms(f["path"])})
        return out

    @Property(bool, notify=changed)
    def hasAny(self):
        return bool(self._shows or self._films)

    # ---------- accueil : vitrine « A suivre », rangee « Reprendre », autres fichiers ----------
    # Ref. app TV d'Apple (tvOS 26) : une vitrine plein cadre sur ce qu'on regarde, puis les rangees.
    def _vitrine(self, path, ms):
        """Grande image (1920 px) prise dans le fichier, gardee en cache ; « » tant qu'elle se fabrique.
        Trois instants candidats (debut d'episode : pas de revelation de fin), on garde le plus lumineux :
        une scene de nuit sous le fondu vers le noir ne se lit plus."""
        out = os.path.join(paths.media_cache(path), "vitrine.jpg")
        if os.path.isfile(out):
            return _url(out)
        if path in self._vitrine_busy:
            return ""
        self._vitrine_busy.add(path)
        times = [ms * f for f in (0.18, 0.30, 0.42)] if ms else [240000, 420000, 600000]

        def work():
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QImage
            best, best_v, tmps = None, -1.0, []
            try:
                for i, t in enumerate(times):
                    c = out[:-4] + f".c{i}.jpg"
                    tmps.append(c)
                    code, _ = jobs.run(["-v", "error", "-y", "-ss", f"{t / 1000:.1f}", "-i", path, "-frames:v", "1",
                                        "-vf", "scale=1920:-2", "-q:v", "3", c], timeout=90)
                    if code != 0 or not os.path.isfile(c):
                        continue
                    img = QImage(c).scaled(48, 27, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    v = sum(img.pixelColor(x, y).lightnessF() for x in range(48) for y in range(27)) / (48 * 27)
                    if v > 0.82:                      # image blanche (flash, generique) : pas mieux qu'une sombre
                        v = 0.0
                    if v > best_v:
                        best, best_v = c, v
                if best:
                    os.replace(best, out)
            finally:
                for c in tmps:
                    if c != best and os.path.isfile(c):
                        os.remove(c)
                self._vitrine_busy.discard(path)
            if os.path.isfile(out):
                self.changed.emit()
        jobs.background(work)
        return ""

    def _still(self, k, s, e):
        """Image officielle de l'episode en grand (TVmaze « original_untouched », ~1536 px), choisie par la
        redaction : jamais une silhouette ou un fondu. None : pas d'image (hors ligne, inconnue) ; « » : en cours."""
        me = ((self._meta(k) or {}).get("eps") or {}).get(f"{s}x{e}", {})
        url = me.get("image", "")
        if "/medium_landscape/" not in url:
            return None
        dest = os.path.join(self.meta_dir, k, f"grand{s}x{e}.jpg")
        if os.path.isfile(dest):
            return _url(dest)
        if os.environ.get("LECTEUR_HORS_LIGNE") == "1" or dest in self._still_failed:
            return None
        if dest in self._vitrine_busy:
            return ""
        self._vitrine_busy.add(dest)

        def work():
            try:
                ok = self._download(url.replace("/medium_landscape/", "/original_untouched/"), dest)
            finally:
                self._vitrine_busy.discard(dest)
            if ok:
                self.changed.emit()
            else:
                self._still_failed.add(dest)
                self.changed.emit()
        jobs.background(work)
        return ""

    def _logo(self, kind, name, year=None):
        """Vrai logo du titre (TMDB, francais d'abord), en cache disque. « » : pas de logo (encore), le QML
        ecrit alors le titre. Un echec est retenu 7 jours pour ne pas interroger TMDB a chaque affichage."""
        from . import tmdb
        k = f"{kind}-{_key(name)}" + (f"-{year}" if year and kind == "movie" else "")
        d = os.path.join(self.meta_dir, "logos")
        dest = os.path.join(d, k + ".png")
        if os.path.isfile(dest):
            return _url(dest)
        none = dest[:-4] + ".aucun"
        if (os.environ.get("LECTEUR_HORS_LIGNE") == "1" or not tmdb.cle() or dest in self._vitrine_busy
                or (os.path.isfile(none) and time.time() - os.path.getmtime(none) < 7 * 86400)):
            return ""
        self._vitrine_busy.add(dest)

        def work():
            try:
                os.makedirs(d, exist_ok=True)
                url = tmdb.logo_url(kind, name, year, UA)
                if url and self._download(url, dest):
                    self.changed.emit()
                elif not url:
                    open(none, "w").close()
            except Exception:
                pass                                  # hors ligne : on reessaiera au prochain affichage
            finally:
                self._vitrine_busy.discard(dest)
        jobs.background(work)
        return ""

    @staticmethod
    def _duree(ms):
        m = round((ms or 0) / 60000)
        return "" if not m else f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d}"

    def _known(self):
        with self._lock:
            return ({os.path.normcase(p) for sh in self._shows.values() for p in sh["eps"].values()}
                    | {os.path.normcase(f["path"]) for f in self._films})

    @Property("QVariant", notify=changed)
    def upNext(self):
        """La video entamee en dernier (« Reprendre »), sinon l'episode qui suit le dernier fini (« A suivre »)."""
        from .library import RESUME_MIN_MS
        lib = self.library
        r = lib._resume_item()
        if r and r.get("position", 0) >= RESUME_MIN_MS:
            v = lib._view(r)
            path, kind = r["path"], "resume"
            image = v["thumb"]
        else:
            # ouverte a peine (S3E1, 3 s) : rien a reprendre, c'est l'episode « A suivre » lui-meme (12/12)
            if r:
                nx = {"path": r["path"]}
            else:
                last = next(iter(lib._visible()), None)
                nx = self.nextEpisode(last["path"]) if last else None
            if not nx:
                return None
            path, kind, v = nx["path"], "next", None
            ms = self._file_ms(path)
            i = parse(path)
            image = self._still(_key(i[1]), i[2], i[3]) if i[0] == "episode" else None
            if image is None:
                image = self._vitrine(path, ms)
        info = parse(path)
        out = {"kind": kind, "path": path, "image": image, "show": "", "summary": "",
               "progress": v["progress"] if v else 0.0, "remaining": v["remaining"] if v else 0}
        if info[0] == "episode":
            _, show, s, e = info
            k = _key(show)
            m = self._meta(k) or {}
            me = (m.get("eps") or {}).get(f"{s}x{e}", {})
            dur = self._file_ms(path) or int(me.get("runtime") or 0) * 60000
            with self._lock:
                out["show"] = k if k in self._shows else ""
            out["title"] = m.get("name") or show
            out["logo"] = self._logo("tv", re.sub(r"\s*\((\d{4})\)$", "", show), None)
            out["meta"] = " · ".join(x for x in (f"Saison {s}, épisode {e}", me.get("title", ""), self._duree(dur)) if x)
            out["summary"] = me.get("summary", "")
        else:
            out["title"] = info[1]
            out["logo"] = self._logo("movie", info[1], info[2]) if info[0] == "film" else ""
            out["meta"] = " · ".join(x for x in (str(info[2]) if info[2] else "", self._duree(self._file_ms(path) or (v or {}).get("duration", 0))) if x)
        return out

    def _tile(self, it):
        """Vue d'une video de l'historique pour l'accueil : titre propre (« The Mentalist », « S2, É17 »)."""
        v = self.library._view(it)
        info = parse(it["path"])
        known = os.path.normcase(it["path"]) in self._known()
        v["logo"] = ""
        if info[0] == "episode":
            m = self._meta(_key(info[1])) or {}
            v["title"], v["sub"] = m.get("name") or info[1], f"S{info[2]}, É{info[3]}"
            v["logo"] = self._logo("tv", re.sub(r"\s*\((\d{4})\)$", "", info[1]), None)
        elif known:
            v["title"], v["sub"] = info[1], ""
            v["logo"] = self._logo("movie", info[1], info[2])
        else:
            v["title"], v["sub"] = v["name"], ""
            if info[0] == "film" and info[2] and not re.search(r"\d{4}-\d{2}-\d{2}", it["path"]):   # pas « WhatsApp Audio 2026-12-04 »          # hors bibliotheque mais nomme comme un film (titre + annee)
                v["logo"] = self._logo("movie", info[1], info[2])
        return v

    # « Reprendre » (12/12, retour du fondateur) : une video ouverte quelques secondes n'est pas « en cours »
    # (Expendables 3 a 23 s), et un episode depasse ne l'est plus (S2E17 entame puis E18 a E23 vus) : seul
    # l'episode le plus recent de chaque serie peut y figurer. Seuil : 2 min (ref. Netflix / Apple TV : une
    # ouverture breve ne cree pas de « Reprendre »).
    IN_PROGRESS_MIN_MS = 120_000

    def _in_progress(self):
        lib = self.library
        hero = lib._resume_item()
        seen_shows = set()
        hinfo = parse(hero["path"]) if hero else None
        if hinfo and hinfo[0] == "episode":
            seen_shows.add(_key(hinfo[1]))
        out = []
        for it in lib._visible():                      # du plus recent au plus ancien
            info = parse(it["path"])
            show = _key(info[1]) if info[0] == "episode" else None
            ok = (it is not hero and not it.get("finished")
                  and it.get("position", 0) >= self.IN_PROGRESS_MIN_MS
                  and show not in seen_shows
                  and it.get("thumb") and os.path.isfile(it["thumb"]))
            if show is not None:
                seen_shows.add(show)                   # les episodes plus anciens de cette serie sont depasses
            if ok:
                out.append(it)
            if len(out) >= 12:
                break
        return out

    @Property("QVariantList", notify=changed)
    def inProgress(self):
        """« Reprendre » : les videos entamees qui ont une image, hors celle de la vitrine."""
        return [self._tile(it) for it in self._in_progress()]

    @Property("QVariantList", notify=changed)
    def others(self):
        """Fichiers ouverts recemment hors bibliotheque (telechargements, audio...), hors « Reprendre »."""
        known = self._known()
        lib = self.library
        skip = {id(lib._resume_item())} | {id(it) for it in self._in_progress()}
        return [self._tile(it) for it in lib._visible()
                if id(it) not in skip and os.path.normcase(it["path"]) not in known][:12]

    @Slot(str, result="QVariant")
    def nextEpisode(self, path):
        """Episode qui suit `path` (« Episode suivant » en fin d'episode, facon Netflix) ; None sinon.
        Cherche dans la bibliotheque, puis dans le dossier du fichier et les dossiers voisins (saisons)."""
        if not path:
            return None
        info = parse(path)
        if info[0] != "episode":
            return None
        _, show, s, e = info
        k = _key(show)
        with self._lock:
            sh = self._shows.get(k)
            eps = dict(sh["eps"]) if sh else {}
        if not any(os.path.normcase(p) == os.path.normcase(path) for p in eps.values()):
            eps = {}
            d = os.path.dirname(path)
            parent = os.path.dirname(d)
            dirs = [d] + ([os.path.join(parent, x) for x in sorted(os.listdir(parent))
                           if os.path.isdir(os.path.join(parent, x)) and os.path.join(parent, x) != d]
                          if parent and os.path.isdir(parent) else [])
            for dd in dirs[:40]:
                try:
                    names = os.listdir(dd)
                except OSError:
                    continue
                for n in names:
                    if os.path.splitext(n)[1].lower() not in EXTS:
                        continue
                    p = os.path.join(dd, n)
                    i = parse(p)
                    if i[0] == "episode" and _key(i[1]) == k:
                        eps.setdefault((i[2], i[3]), p)
        later = sorted(se for se in eps if se > (s, e))
        if not later:
            return None
        ns, ne = later[0]
        p = os.path.normpath(eps[(ns, ne)])
        me =((self._meta(k) or {}).get("eps") or {}).get(f"{ns}x{ne}", {})
        return {"path": p, "season": ns, "number": ne, "title": me.get("title") or f"Épisode {ne}",
                "thumb": _url(os.path.join(self.meta_dir, k, f"ep{ns}x{ne}.jpg"))}

    @Slot(str, result="QVariant")
    def show(self, k):
        with self._lock:
            sh = self._shows.get(k)
        if not sh:
            return None
        m = self._meta(k) or {}
        meps = m.get("eps", {})
        d = os.path.join(self.meta_dir, k)
        seasons = {}
        last_watched = None
        for (s, e), p in sorted(sh["eps"].items()):
            me = meps.get(f"{s}x{e}", {})
            prog, fin, dur = self._progress(p)
            it = self.library._find(p)
            if it and it.get("last") and (last_watched is None or it["last"] > last_watched[0]):
                last_watched = (it["last"], s, e, fin)
            seasons.setdefault(s, []).append({
                "path": p, "season": s, "number": e, "title": me.get("title") or f"Épisode {e}",
                "summary": me.get("summary", ""), "thumb": _url(os.path.join(d, f"ep{s}x{e}.jpg")),
                "duration": dur or self._file_ms(p) or int(me.get("runtime") or 0) * 60000, "progress": prog, "finished": fin})
        # « A suivre » : l'episode entame, sinon celui qui suit le dernier regarde, sinon le tout premier
        flat = [ep for s in sorted(seasons) for ep in seasons[s]]
        nxt = flat[0] if flat else None
        if last_watched:
            _, ls, le, lfin = last_watched
            i = next((i for i, ep in enumerate(flat) if ep["season"] == ls and ep["number"] == le), None)
            if i is not None:
                nxt = flat[i + 1] if lfin and i + 1 < len(flat) else flat[i]
        return {"key": k, "name": m.get("name") or sh["name"], "logo": self._logo("tv", re.sub(r"\s*\((\d{4})\)$", "", sh["name"]), None),
                "summary": m.get("summary", ""),
                "year": m.get("year", ""), "genres": m.get("genres", []), "poster": _url(m.get("poster", "")),
                "seasons": [{"number": s, "episodes": seasons[s]} for s in sorted(seasons)],
                "next": nxt}
