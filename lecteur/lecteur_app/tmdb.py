"""Logos de titres (« clearlogo ») depuis TMDB, facon Netflix / Apple TV : le vrai logo du film ou de la serie,
en francais d'abord, sinon anglais, sinon sans langue. La cle n'est pas dans le depot public : elle vient de
LECTEUR_TMDB_CLE ou du module _tmdb_cle.py (ignore par git, ajoute a la construction). Sans cle : pas de logo,
le titre reste ecrit en Mona Sans."""
import json
import os
import urllib.parse
import urllib.request

API = "https://api.themoviedb.org/3"
IMG = "https://image.tmdb.org/t/p/w500"          # 500 px de large : net jusqu'a ~2x la taille affichee


def cle():
    k = os.environ.get("LECTEUR_TMDB_CLE", "").strip()
    if k:
        return k
    try:
        from ._tmdb_cle import CLE
        return CLE
    except Exception:
        return ""


def _get(path, ua, **q):
    q["api_key"] = cle()
    req = urllib.request.Request(f"{API}{path}?{urllib.parse.urlencode(q)}", headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def logo_url(kind, name, year, ua):
    """URL du meilleur logo, « » si aucun. kind : « tv » ou « movie ». Leve une exception si le reseau echoue."""
    q = {"query": name, "language": "fr-FR"}
    if year:
        q["first_air_date_year" if kind == "tv" else "year"] = year
    res = _get(f"/search/{kind}", ua, **q).get("results") or []
    if not res and year:
        q.pop("first_air_date_year", None)
        q.pop("year", None)
        res = _get(f"/search/{kind}", ua, **q).get("results") or []
    if not res:
        return ""
    logos = _get(f"/{kind}/{res[0]['id']}/images", ua, include_image_language="fr,en,null").get("logos") or []
    for lang in ("fr", "en", None):
        cand = [l for l in logos if l.get("iso_639_1") == lang]
        if cand:
            best = max(cand, key=lambda l: (l.get("vote_average") or 0, l.get("vote_count") or 0))
            return IMG + best["file_path"]
    return ""
