"""Noms de langue lisibles (dans leur propre langue, comme « Français », « English ») et noms de codecs."""

# code ISO 639-1 -> nom dans la langue elle-meme
AUTONYMS = {
    "fr": "Français", "en": "English", "es": "Español", "de": "Deutsch", "it": "Italiano", "pt": "Português",
    "nl": "Nederlands", "sv": "Svenska", "da": "Dansk", "no": "Norsk", "nb": "Norsk", "fi": "Suomi",
    "pl": "Polski", "cs": "Čeština", "sk": "Slovenčina", "hu": "Magyar", "ro": "Română", "el": "Ελληνικά",
    "tr": "Türkçe", "ru": "Русский", "uk": "Українська", "bg": "Български", "sr": "Српски", "hr": "Hrvatski",
    "sl": "Slovenščina", "ar": "العربية", "he": "עברית", "fa": "فارسی", "hi": "हिन्दी", "bn": "বাংলা",
    "ta": "தமிழ்", "te": "తెలుగు", "th": "ไทย", "vi": "Tiếng Việt", "id": "Bahasa Indonesia", "ms": "Bahasa Melayu",
    "zh": "中文", "ja": "日本語", "ko": "한국어", "ca": "Català", "eu": "Euskara", "gl": "Galego", "is": "Íslenska",
    "et": "Eesti", "lv": "Latviešu", "lt": "Lietuvių", "la": "Latina", "ga": "Gaeilge", "cy": "Cymraeg",
    "br": "Brezhoneg", "co": "Corsu", "oc": "Occitan", "sq": "Shqip", "mk": "Македонски", "ka": "ქართული",
    "hy": "Հայերեն", "az": "Azərbaycanca", "kk": "Қазақ", "ur": "اردو", "tl": "Tagalog", "sw": "Kiswahili",
    "af": "Afrikaans", "am": "አማርኛ", "ber": "Tamaziɣt", "kab": "Taqbaylit",
}

# ISO 639-2 (bibliographique et terminologique) -> 639-1
ISO3 = {
    "fre": "fr", "fra": "fr", "eng": "en", "spa": "es", "ger": "de", "deu": "de", "ita": "it", "por": "pt",
    "dut": "nl", "nld": "nl", "swe": "sv", "dan": "da", "nor": "no", "nob": "nb", "fin": "fi", "pol": "pl",
    "cze": "cs", "ces": "cs", "slo": "sk", "slk": "sk", "hun": "hu", "rum": "ro", "ron": "ro", "gre": "el",
    "ell": "el", "tur": "tr", "rus": "ru", "ukr": "uk", "bul": "bg", "srp": "sr", "hrv": "hr", "slv": "sl",
    "ara": "ar", "heb": "he", "per": "fa", "fas": "fa", "hin": "hi", "ben": "bn", "tam": "ta", "tel": "te",
    "tha": "th", "vie": "vi", "ind": "id", "may": "ms", "msa": "ms", "chi": "zh", "zho": "zh", "jpn": "ja",
    "kor": "ko", "cat": "ca", "baq": "eu", "eus": "eu", "glg": "gl", "ice": "is", "isl": "is", "est": "et",
    "lav": "lv", "lit": "lt", "lat": "la", "gle": "ga", "wel": "cy", "cym": "cy", "bre": "br", "cos": "co",
    "oci": "oc", "alb": "sq", "sqi": "sq", "mac": "mk", "mkd": "mk", "geo": "ka", "kat": "ka", "arm": "hy",
    "hye": "hy", "aze": "az", "kaz": "kk", "urd": "ur", "tgl": "tl", "fil": "tl", "swa": "sw", "afr": "af",
    "amh": "am", "ber": "ber", "kab": "kab",
}

# noms anglais / francais frequents dans les metadonnees -> 639-1
NAMES = {
    "french": "fr", "français": "fr", "francais": "fr", "english": "en", "anglais": "en", "spanish": "es",
    "espagnol": "es", "german": "de", "allemand": "de", "italian": "it", "italien": "it", "japanese": "ja",
    "japonais": "ja", "portuguese": "pt", "russian": "ru", "chinese": "zh", "korean": "ko", "arabic": "ar",
    "arabe": "ar", "dutch": "nl",
}

UNDETERMINED = {"", "und", "unk", "mis", "mul", "zxx", "none", "unknown", "?"}


def iso1(code):
    if not code:
        return None
    c = code.strip().lower().replace("_", "-")
    if c in UNDETERMINED:
        return None
    base = c.split("-")[0]
    if base in AUTONYMS:
        return base
    if base in ISO3:
        return ISO3[base]
    if c in NAMES:
        return NAMES[c]
    return None


def autonym(code):
    c = iso1(code)
    return AUTONYMS.get(c) if c else None


def fourcc(n):
    try:
        b = int(n).to_bytes(4, "little")
        return b.decode("latin-1")
    except Exception:
        return "????"


AUDIO_CODECS = {
    "mp4a": "AAC", "a52 ": "AC3", "eac3": "E-AC3", "dts ": "DTS", "dtsh": "DTS-HD", "mpga": "MP3", "mp3 ": "MP3",
    "flac": "FLAC", "Opus": "Opus", "opus": "Opus", "vorb": "Vorbis", "trhd": "TrueHD", "mlp ": "MLP", "alac": "ALAC",
    "wma1": "WMA", "wma2": "WMA", "wmap": "WMA Pro", "lpcm": "PCM", "araw": "PCM", "s16l": "PCM", "s24l": "PCM",
    "s32l": "PCM", "f32l": "PCM", "twos": "PCM", "sowt": "PCM", "s16b": "PCM", "fl32": "PCM", "u8  ": "PCM",
    "amrn": "AMR", "ac-4": "AC-4", "atrc": "ATRAC",
}

SUB_CODECS = {
    "subt": "SRT", "ssa ": "ASS", "tx3g": "Texte", "wvtt": "WebVTT", "TEXT": "Texte", "spu ": "VobSub",
    "bdpg": "PGS", "dvbs": "DVB", "telx": "Télétexte", "c608": "CC", "c708": "CC", "ttml": "TTML", "kate": "Kate",
    "usf ": "USF", "XSUB": "XSUB", "arba": "ARIB", "cvd ": "CVD", "ogt ": "OGT", "scte": "SCTE-27", "bdtx": "Texte",
}

# pistes que l'on dessine nous-memes (texte simple) ; ASS/SSA et images : dessines par VLC dans l'image
TEXT_SUB_FOURCC = {"subt", "tx3g", "wvtt", "TEXT", "bdtx"}


def channels_label(n):
    return {1: "Mono", 2: "Stéréo", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}.get(n, f"{n} canaux" if n else "")


_STYLED = {"stylé", "style", "styled", "styles", "stylés"}


def sub_detail(title, codec):
    """Detail gris d'une piste de sous-titres, sans redite : le titre perd le nom du format qu'il repete
    (« Stylé (ASS) » + ASS -> « ASS stylé »)."""
    import re
    t = (title or "").strip()
    if t and codec:
        t = re.sub(r"[(\[]?\b" + re.escape(codec) + r"\b[)\]]?", "", t, flags=re.I)
        t = re.sub(r"\s{2,}", " ", t).strip(" -·,()[]")
    styled = codec == "ASS" and (t.lower() in _STYLED or not t)
    if styled:
        return ["ASS stylé"]
    return [p for p in (t, codec) if p]
