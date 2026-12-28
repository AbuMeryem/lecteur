"""Sous-titres texte dessines par l'appli : lecture SRT / WebVTT, recherche du texte courant,
extraction des pistes texte integrees (ffmpeg, en arriere-plan, mises en cache)."""
import bisect
import html
import os
import re

from . import jobs, paths

_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[,.](\d{1,3})")


def _ms(m):
    h = int(m.group(1) or 0)
    frac = m.group(4).ljust(3, "0")
    return ((h * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000 + int(frac)


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


_TAG_KEEP = re.compile(r"</?(i|b|u)>", re.I)


_AN = re.compile(r"\\an([1-9])")          # ASS : pave numerique (7, 8, 9 = haut ; 1, 2, 3 = bas)
_A = re.compile(r"\\a(\d{1,2})(?!\d)")    # SSA ancien : 1-3 bas, 5-7 haut, 9-11 milieu


def position_ass(n, legacy=False):
    """Numero d'alignement ASS (ou SSA ancien) -> "top" | "bottom" | None (milieu)."""
    if legacy:
        return "bottom" if n in (1, 2, 3) else "top" if n in (5, 6, 7) else None
    return "bottom" if n in (1, 2, 3) else "top" if n in (7, 8, 9) else None


def tag_position(text):
    """Consigne de position ecrite dans la replique ({\\an8}, {\\a6}) -> "top" | "bottom" | None."""
    for block in re.findall(r"\{([^}]*)\}", text):
        m = _AN.search(block)
        if m:
            return position_ass(int(m.group(1)))
        m = _A.search(block)
        if m:
            return position_ass(int(m.group(1)), legacy=True)
    return None


def clean(text):
    """Texte de cue -> (texte riche minimal pour Text.StyledText, consigne de position "top" | "bottom" | None)."""
    pos = tag_position(text)
    t = re.sub(r"\{\\i1\}", "<i>", text)
    t = re.sub(r"\{\\i0\}", "</i>", t)
    t = re.sub(r"\{\\b1\}", "<b>", t)
    t = re.sub(r"\{\\b0\}", "</b>", t)
    t = re.sub(r"\{[^}]*\}", "", t)                         # autres balises ASS
    t = t.replace("\\N", "\n").replace("\\n", "\n").replace("\\h", " ")
    keep = []

    def stash(m):
        keep.append(m.group(0).lower())
        return f"\x00{len(keep) - 1}\x00"
    t = _TAG_KEEP.sub(stash, t)
    t = re.sub(r"<[^>]+>", "", t)                           # <font>, <c.classe>, <v Nom>...
    t = html.escape(html.unescape(t), quote=False).replace("'", "’")    # apostrophe typographique
    t = re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], t)
    lines = [l.strip() for l in t.strip().split("\n")]
    t = "<br>".join(l for l in lines if l)
    return t, pos


def vtt_line(settings):
    """Reglage WebVTT « line: » d'une replique -> "top" | "bottom" | None. Un nombre compte les lignes depuis le haut
    (0, 1...) ou depuis le bas (-1, -2...) ; un pourcentage place la replique dans la hauteur de l'image. Une ligne
    WebVTT mesure 5,33 % de la hauteur (taille de texte par defaut) : la ligne 9 est encore dans la moitie haute."""
    m = re.search(r"(?:^|\s)line:(-?\d+(?:\.\d+)?)(%?)", settings)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2):
        return "top" if v < 50 else "bottom"
    return "top" if 0 <= v * 5.33 < 50 else "bottom"


def parse_srt(text, vtt=False):
    cues = []
    blocks = re.split(r"\r?\n\s*\r?\n", text.replace("\r\n", "\n").strip())
    for b in blocks:
        lines = b.split("\n")
        for i, line in enumerate(lines[:3]):
            if "-->" in line:
                a, _, c = line.partition("-->")
                ma, mc = _TIME.search(a), _TIME.search(c)
                if ma and mc:
                    body = "\n".join(lines[i + 1:])
                    t, pos = clean(body)
                    if vtt and pos is None:
                        pos = vtt_line(c[mc.end():])
                    if t:
                        cues.append((_ms(ma), _ms(mc), t, pos))
                break
    cues.sort(key=lambda c: c[0])
    return cues


def parse_vtt(text):
    text = re.sub(r"^WEBVTT[^\n]*\n", "", text.replace("\r\n", "\n"))
    text = re.sub(r"(?ms)^(NOTE|STYLE|REGION)\b.*?(\n\n|\Z)", "", text)
    return parse_srt(text, vtt=True)


_ASS_T = re.compile(r"(\d+):(\d{2}):(\d{2})[.:](\d{1,3})")


def _ass_ms(s):
    m = _ASS_T.search(s)
    if not m:
        return None
    frac = m.group(4)
    ms = int(frac) * (10 if len(frac) == 2 else (100 if len(frac) == 1 else 1))
    return ((int(m.group(1)) * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000 + ms


def parse_ass(text):
    cues, fields, section = [], None, ""
    style_fields, styles, legacy = None, {}, False      # nom de style -> "top" | "bottom" | None
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if s.startswith("["):
            section = s.lower()
            if section == "[v4 styles]":                # SSA ancien : autre numerotation des alignements
                legacy = True
            continue
        if section in ("[v4+ styles]", "[v4 styles]"):
            if s.lower().startswith("format:"):
                style_fields = [f.strip().lower() for f in s[7:].split(",")]
            elif s.lower().startswith("style:") and style_fields:
                d = dict(zip(style_fields, (p.strip() for p in s[6:].split(","))))
                try:
                    styles[d.get("name", "").lower()] = position_ass(int(d.get("alignment", "2")), legacy)
                except ValueError:
                    pass
            continue
        if section != "[events]":
            continue
        if s.lower().startswith("format:"):
            fields = [f.strip().lower() for f in s[7:].split(",")]
            continue
        if not s.lower().startswith("dialogue:") or not fields:
            continue
        parts = s[9:].split(",", len(fields) - 1)
        if len(parts) < len(fields):
            continue
        d = dict(zip(fields, parts))
        body = d.get("text", "")
        if re.search(r"\\p[1-9]", body):           # dessins vectoriels : rien a afficher en texte
            continue
        a, b = _ass_ms(d.get("start", "")), _ass_ms(d.get("end", ""))
        if a is None or b is None:
            continue
        t, pos = clean(body)
        if pos is None:
            # style du haut defini dans l'en-tete ; un style du bas est la valeur par defaut de tout fichier : ce
            # n'est pas une consigne (le texte incruste dans l'image peut alors faire monter la replique)
            st = styles.get(d.get("style", "").strip().lstrip("*").lower())
            pos = "top" if st == "top" else None
        if t:
            cues.append((a, b, t, pos))
    cues.sort(key=lambda c: c[0])
    return cues


_ASS_COMPLEX = re.compile(r"\\(pos|move|k|kf|ko|K|p[1-9]|clip|iclip|org|frx|fry|frz|fax|fay)\b|\\(pos|move|clip|org)\(")


def ass_is_complex(text):
    """Vrai si le fichier ASS fait de la mise en page (positions, karaoke, dessins) : on le confie alors a VLC
    (libass, rendu fidele). Sinon ce n'est que du dialogue : on le dessine avec la typo de l'appli."""
    lines = [l for l in text.split("\n") if l.lstrip().lower().startswith("dialogue:")]
    if not lines:
        return False
    n = sum(1 for l in lines if _ASS_COMPLEX.search(l))
    return n / len(lines) > 0.05


def load(path):
    ext = os.path.splitext(path)[1].lower()
    t = read_text(path)
    if ext == ".vtt":
        return parse_vtt(t)
    if ext in (".ass", ".ssa"):
        return parse_ass(t)
    return parse_srt(t)


class Cues:
    """Recherche du (des) texte(s) actif(s) a un instant donne."""

    def __init__(self, cues):
        self.cues = cues
        self.starts = [c[0] for c in cues]
        self.maxlen = max((c[1] - c[0] for c in cues), default=0)

    def at(self, ms):
        """(texte, consigne "top" | "bottom" | None, debut, fin) des repliques affichees a l'instant ms."""
        i = bisect.bisect_right(self.starts, ms)
        out, poss, a, b = [], set(), None, None
        j = i - 1
        while j >= 0 and self.cues[j][0] >= ms - self.maxlen:
            s, e, t, p = self.cues[j]
            if s <= ms < e:
                out.append(t)
                poss.add(p)
                a = s if a is None else min(a, s)
                b = e if b is None else max(b, e)
            j -= 1
        out.reverse()
        pos = "top" if "top" in poss else "bottom" if "bottom" in poss else None
        return "<br>".join(out), pos, a, b


# ---------- fichiers voisins ----------
SUB_EXT = (".srt", ".vtt", ".ass", ".ssa")


def neighbours(video_path):
    """Sous-titres a cote de la video : meme nom de base (film.srt, film.fr.srt, film_fr.srt...)."""
    d = os.path.dirname(video_path)
    base = os.path.splitext(os.path.basename(video_path))[0].lower()
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in sorted(names):
        stem, ext = os.path.splitext(n)
        if ext.lower() in SUB_EXT and stem.lower().startswith(base):
            out.append(os.path.join(d, n))
    for sub in ("Subs", "subs", "Sous-titres"):
        sd = os.path.join(d, sub)
        if os.path.isdir(sd):
            for n in sorted(os.listdir(sd)):
                if os.path.splitext(n)[1].lower() in SUB_EXT:
                    out.append(os.path.join(sd, n))
    return out


def guess_lang(sub_path, video_path):
    """film.fr.srt -> 'fr' ; film_eng.srt -> 'eng'."""
    base = os.path.splitext(os.path.basename(video_path))[0]
    stem = os.path.splitext(os.path.basename(sub_path))[0]
    rest = stem[len(base):] if stem.lower().startswith(base.lower()) else stem
    for part in re.split(r"[._\-\s\[\]()]+", rest):
        if 2 <= len(part) <= 3 or part.lower() in ("french", "english", "spanish", "german"):
            from .langues import iso1
            if iso1(part):
                return part
    return None


# ---------- extraction des pistes texte integrees ----------
TEXT_CODECS_FF = {"subrip", "srt", "mov_text", "webvtt", "text"}


def _outputs(todo, suffix):
    args, tmp = [], []
    for o, kind, p in todo:
        t = p + suffix
        if kind == "ass":
            args += ["-map", f"0:s:{o}", "-c:s", "copy", "-f", "ass", t]
        else:
            args += ["-map", f"0:s:{o}", "-c:s", "srt", "-f", "srt", t]
        tmp.append((o, p, t))
    return args, tmp


WINDOW_MS = 60000       # fenetre extraite tout de suite autour de la position de lecture (petite : vite lue,
#                         meme pendant que l'extraction complete occupe un disque lent ; la suivante est demandee
#                         20 s avant la fin de celle-ci)
WINDOW_TIMEOUT = 30     # s : au-dela, on garde ce qui est lu et l'appelant redemande la suite
WINDOW_MARGIN = 2000    # ms : une replique peut etre rangee dans le fichier un peu apres le son du meme instant
NORMAL_PRIORITY = 0x00000020    # lecture legere (aucun decodage) et attendue a l'ecran : pas en priorite basse


def extract_window(video_path, tracks, start_ms, done_cb, tag=0, alive=None):
    """Repliques des pistes texte [(ordinal, kind)] sur WINDOW_MS a partir de start_ms (saut direct dans le fichier,
    -ss avant -i), servies AU FIL de la lecture du fichier, sans attendre la fin de ffmpeg.
    done_cb(dict ordinal -> chemin, debut ms, fin couverte ms, fini) est appele depuis ce thread a chaque avancee.

    25/12 : la premiere version attendait la fin de ffmpeg. Mesure : -t ne borne pas les pistes de sous-titres,
    ffmpeg lisait tout le reste du fichier (18,7 Go sur disque dur : arret force a 120 s, 3 minutes sans
    sous-titres). D'ou l'horloge : le son est copie vers rien, -progress dit jusqu'ou le fichier est lu, et c'est
    NOUS qui arretons ffmpeg quand la fenetre est lue. Avec -copyts cette horloge part du premier rapport, pas du
    debut : elle retarde un peu, donc on lit un peu trop, jamais trop peu.
    -copyts -start_at_zero : horodatages du fichier, comptes depuis son debut comme le fait VLC. Sans -copyts, ffmpeg
    recale chaque sortie sur sa premiere replique lue (mesure : 0,5 et 1,9 s de decalage selon l'endroit).
    tag : numero de la demande (fichiers distincts, l'appelant efface ceux qu'il remplace).
    alive() : faux quand la demande est depassee (saut, autre fichier) : on arrete tout de suite."""
    import threading
    import time
    cache = paths.media_cache(video_path)
    a = max(0, int(start_ms))
    files, outs = {}, []
    for o, kind in tracks:
        p = os.path.join(cache, f"sous-titres-{o}.fenetre-{tag}.{kind}")
        files[o] = p
        outs += ["-map", f"0:s:{o}", "-c:s", "copy" if kind == "ass" else "srt", "-flush_packets", "1",
                 # ASS : ffmpeg retient toutes les repliques tant qu'il n'a pas vu la numero 0 du fichier ; lu en route,
                 # il n'ecrivait donc rien (28/12 : pas de sous-titres avant la lecture du fichier entier)
                 *(["-ignore_readorder", "1", "-f", "ass"] if kind == "ass" else ["-f", "srt"]), p]
    def present():
        return {o: p for o, p in files.items() if os.path.isfile(p)}

    def sizes():
        return tuple(os.path.getsize(p) if os.path.isfile(p) else -1 for p in files.values())

    def read(source):
        """Une lecture, avec le flux source ("0:a:0?" ou "0:v:0?") pour horloge. Renvoie (fenetre lue en entier,
        horloge ms, echec immediat), ou None si ffmpeg est absent."""
        proc = jobs.popen(["-v", "error", "-y", "-ss", f"{a / 1000:.3f}", "-copyts", "-start_at_zero",
                           "-i", video_path, *outs, "-map", source, "-c", "copy", "-f", "null", "-",
                           "-progress", "pipe:1", "-stats_period", "0.2"], stdout=True, priority=NORMAL_PRIORITY)
        if proc is None:
            return None
        # garde-fou : la boucle ne teste le delai qu'a l'arrivee d'un rapport ; si ffmpeg n'en envoie plus, on l'arrete
        guard = threading.Timer(WINDOW_TIMEOUT + 3, proc.kill)
        guard.daemon = True
        guard.start()
        t0, clock, seen, sent, stopped, reached = time.monotonic(), 0, None, 0, False, False
        try:
            for raw in proc.stdout:                 # un rapport toutes les 0,2 s
                if raw.startswith(b"out_time_us="):
                    try:
                        clock = max(clock, int(raw[12:]) // 1000)
                    except ValueError:
                        pass
                    continue
                if not raw.startswith(b"progress="):
                    continue
                if reached or time.monotonic() - t0 > WINDOW_TIMEOUT or (alive is not None and not alive()):
                    stopped = True
                    break
                # fenetre lue : encore un rapport (0,2 s), le temps que les dernieres repliques s'ecrivent, puis arret
                reached = clock >= WINDOW_MS - 500
                s = sizes()
                if s != seen or clock - sent >= 1000:       # nouvelles repliques, ou passage sans parole deja lu
                    seen, sent = s, clock
                    done_cb(present(), a, a + max(0, clock - WINDOW_MARGIN), False)
        finally:
            guard.cancel()
            if proc.poll() is None:
                proc.kill()
            try:
                proc.stdout.close()
            except OSError:
                pass
            proc.wait()
        ok = not stopped and proc.returncode == 0
        return reached or ok, clock, not stopped and not ok and clock == 0

    whole, clock = False, 0
    for source in ("0:a:0?", "0:v:0?"):         # fichier sans son : ffmpeg refuse la sortie vide, l'image sert d'horloge
        r = read(source)
        if r is None:
            break
        whole, clock, dead = r
        if not dead or (alive is not None and not alive()):
            break
    done_cb(present(), a, a + (WINDOW_MS - WINDOW_MARGIN if whole else max(0, clock - WINDOW_MARGIN)), True)


def extract_text_tracks(video_path, tracks, done_cb, window=None):
    """Extrait en un seul passage les pistes de sous-titres texte [(ordinal, "srt"|"ass")] (ordinal parmi
    les flux de sous-titres) vers le cache. done_cb(dict ordinal -> chemin) est appele depuis un thread.
    window = (position ms, rappel, numero, alive) : d'abord une fenetre autour de la position (extract_window),
    servie au fil de sa lecture, puis le fichier entier (qui la remplace)."""
    cache = paths.media_cache(video_path)
    try:                                    # fenetres laissees par une session precedente (appli fermee en lecture)
        for name in os.listdir(cache):
            if name.startswith("sous-titres-") and ".fenetre-" in name:
                try:
                    os.remove(os.path.join(cache, name))
                except OSError:
                    pass
    except OSError:
        pass
    result, todo = {}, []
    for o, kind in tracks:
        p = os.path.join(cache, f"sous-titres-{o}.{kind}")
        if os.path.isfile(p) and os.path.getsize(p) > 0:
            result[o] = p
        else:
            todo.append((o, kind, p))
    if not todo:
        done_cb(result)
        return

    def work():
        if window is not None:
            extract_window(video_path, [(o, k) for o, k, _ in todo], *window)
        outs, tmp = _outputs(todo, ".part")
        code, err = jobs.run(["-v", "error", "-y", "-i", video_path, *outs], timeout=1800)
        for o, p, t in tmp:
            if os.path.isfile(t) and os.path.getsize(t) > 0:
                os.replace(t, p)
                result[o] = p
        done_cb(result)
    jobs.background(work)
