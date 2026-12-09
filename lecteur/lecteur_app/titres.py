"""Titre lisible d'un fichier video : on retire les mentions techniques des noms de « releases »
(« Film (2012) MULTi VFF 2160p 10bit HDR BluRay x265 - GRP.mkv » -> « Film (2012) »).
Prudent : on ne touche au nom que s'il porte au moins deux mentions techniques."""
import os
import re

_TAGS = re.compile(
    r"^(multi|vff|vfq|vfi|vf2?|vostfr|vo|truefrench|french|subfrench|2160p|1080p|720p|480p|4k|4klight|uhd|hdr10?\+?|hdr|"
    r"dv|dolby|vision|sdr|10bit|8bit|bluray|blu-ray|bdrip|brrip|remux|web|web-?dl|webrip|hdtv|dvdrip|x26[45]|h\.?26[45]|"
    r"hevc|avc|aac|he-aac|ac3|eac3|dts|dts-hd|truehd|atmos|ddp?\d?\.?\d?|[257]\.[01]|proper|repack|extended|imax)$", re.I)


def titre(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    words = stem.replace("_", " ").split()
    if len(words) <= 1 and "." in stem:
        words = stem.replace(".", " ").split()
    hits = [i for i, w in enumerate(words) if _TAGS.match(w.strip("[]()-"))]
    if len(hits) < 2:
        return stem
    t = " ".join(words[:hits[0]]).strip(" -.")
    return t or stem
