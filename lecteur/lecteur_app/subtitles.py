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


def clean(text):
    """Texte de cue -> texte riche minimal (italique, gras, souligne) pour Text.StyledText."""
    top = bool(re.search(r"\{\\an[789]\}", text))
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
    return t, top


def parse_srt(text):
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
                    t, top = clean(body)
                    if t:
                        cues.append((_ms(ma), _ms(mc), t, top))
                break
    cues.sort(key=lambda c: c[0])
    return cues


def parse_vtt(text):
    text = re.sub(r"^WEBVTT[^\n]*\n", "", text.replace("\r\n", "\n"))
    text = re.sub(r"(?ms)^(NOTE|STYLE|REGION)\b.*?(\n\n|\Z)", "", text)
    return parse_srt(text)


_ASS_T = re.compile(r"(\d+):(\d{2}):(\d{2})[.:](\d{1,3})")


def _ass_ms(s):
    m = _ASS_T.search(s)
    if not m:
        return None
    frac = m.group(4)
    ms = int(frac) * (10 if len(frac) == 2 else (100 if len(frac) == 1 else 1))
    return ((int(m.group(1)) * 60 + int(m.group(2))) * 60 + int(m.group(3))) * 1000 + ms


def parse_ass(text):
    cues, fields, in_events = [], None, False
    for line in text.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if s.startswith("["):
            in_events = s.lower() == "[events]"
            continue
        if not in_events:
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
        t, top = clean(body)
        if t:
            cues.append((a, b, t, top))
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
        i = bisect.bisect_right(self.starts, ms)
        out, top = [], False
        j = i - 1
        while j >= 0 and self.cues[j][0] >= ms - self.maxlen:
            s, e, t, tp = self.cues[j]
            if s <= ms < e:
                out.append(t)
                top = top or tp
            j -= 1
        out.reverse()
        return "<br>".join(out), top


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


def extract_text_tracks(video_path, tracks, done_cb):
    """Extrait en un seul passage les pistes de sous-titres texte [(ordinal, "srt"|"ass")] (ordinal parmi
    les flux de sous-titres) vers le cache. done_cb(dict ordinal -> chemin) est appele depuis un thread."""
    cache = paths.media_cache(video_path)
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
        args = ["-v", "error", "-y", "-i", video_path]
        tmp = []
        for o, kind, p in todo:
            t = p + ".part"
            if kind == "ass":
                args += ["-map", f"0:s:{o}", "-c:s", "copy", "-f", "ass", t]
            else:
                args += ["-map", f"0:s:{o}", "-c:s", "srt", "-f", "srt", t]
            tmp.append((o, p, t))
        code, err = jobs.run(args, timeout=1800)
        for o, p, t in tmp:
            if os.path.isfile(t) and os.path.getsize(t) > 0:
                os.replace(t, p)
                result[o] = p
        done_cb(result)
    jobs.background(work)
