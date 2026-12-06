"""Numbers, units and symbols as words, before text reaches a voice (stdlib only, so tests run anywhere).

Kokoro reads English through a lexicon that has no digits at all ("61 degrees" came out as "degrees"), and
Supertonic garbles digits in Portuguese, so every number is spelled out here, in the conversation's language.
"""
import re

# ---------------------------------------------------------------- English
_EN_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
            "sixteen seventeen eighteen nineteen").split()
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _en(n):
    if n < 20:
        return _EN_ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _EN_TENS[t] + (" " + _EN_ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return _EN_ONES[h] + " hundred" + (" and " + _en(r) if r else "")
    for div, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= div:
            q, r = divmod(n, div)
            return _en(q) + " " + name + (((" and " if r < 100 else " ") + _en(r)) if r else "")
    return str(n)


def _en_pairs(n):
    """1100-9999 the way English says years and model numbers: nineteen ninety, twenty twenty six, forty sixty."""
    if 2000 <= n <= 2009:
        return "two thousand" + (" and " + _en(n - 2000) if n > 2000 else "")
    hi, lo = divmod(n, 100)
    return _en(hi) + " " + ("hundred" if lo == 0 else "oh " + _en(lo) if lo < 10 else _en(lo))


_EN_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
           "twelve": "twelfth"}


def _en_ordinal(n):
    words = _en(n).split()
    last = words[-1]
    words[-1] = _EN_ORD.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join(words)


# ---------------------------------------------------------------- European Portuguese
_PT_ONES = ("zero um dois três quatro cinco seis sete oito nove dez onze doze treze catorze quinze dezasseis "
            "dezassete dezoito dezanove").split()
_PT_TENS = "_ _ vinte trinta quarenta cinquenta sessenta setenta oitenta noventa".split()
_PT_HUNDREDS = "_ cento duzentos trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos".split()


def _pt_join(head, r):
    if not r:
        return head
    return head + (" e " if r < 100 or (r < 1000 and r % 100 == 0) else " ") + _pt(r)


def _pt(n):
    if n < 20:
        return _PT_ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _PT_TENS[t] + (" e " + _PT_ONES[o] if o else "")
    if n == 100:
        return "cem"
    if n < 1000:
        h, r = divmod(n, 100)
        return _PT_HUNDREDS[h] + (" e " + _pt(r) if r else "")
    if n < 10 ** 6:
        q, r = divmod(n, 1000)
        return _pt_join("mil" if q == 1 else _pt(q) + " mil", r)
    if n < 10 ** 9:
        q, r = divmod(n, 10 ** 6)
        return _pt_join("um milhão" if q == 1 else _pt(q) + " milhões", r)
    if n < 10 ** 12:                                   # (Portugal counts the long scale: mil milhões)
        q, r = divmod(n, 10 ** 9)
        return _pt_join(("mil" if q == 1 else _pt(q) + " mil") + " milhões", r)
    return str(n)


# ---------------------------------------------------------------- Spanish
_ES_ONES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
            "diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco "
            "veintiséis veintisiete veintiocho veintinueve").split()
_ES_TENS = "_ _ veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
_ES_HUNDREDS = ("_ ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos "
                "novecientos").split()


def _es(n):
    if n < 30:
        return _ES_ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return _ES_TENS[t] + (" y " + _ES_ONES[o] if o else "")
    if n == 100:
        return "cien"
    if n < 1000:
        h, r = divmod(n, 100)
        return _ES_HUNDREDS[h] + (" " + _es(r) if r else "")
    if n < 10 ** 6:
        q, r = divmod(n, 1000)
        return ("mil" if q == 1 else _es(q) + " mil") + (" " + _es(r) if r else "")
    if n < 10 ** 12:
        q, r = divmod(n, 10 ** 6)
        return ("un millón" if q == 1 else _es(q) + " millones") + (" " + _es(r) if r else "")
    return str(n)


# ---------------------------------------------------------------- the words each language needs
LANG = {
    "en": {"num": _en, "point": "point", "minus": "minus", "to": "to", "by": "by", "and": "and", "plus": "plus",
           "equals": "equals", "at": "at", "about": "about", "number": "number", "percent": "percent",
           "degrees": ("degree", "degrees"), "oclock": "o'clock", "cents_join": " ", "dot": "point",
           "money": {"€": ("euro", "euros"), "$": ("dollar", "dollars"), "£": ("pound", "pounds")},
           "months": "January February March April May June July August September October November December"
           .split()},
    "pt": {"num": _pt, "point": "vírgula", "minus": "menos", "to": "a", "by": "por", "and": "e", "plus": "mais",
           "equals": "igual a", "at": "arroba", "about": "cerca de", "number": "número", "percent": "por cento",
           "degrees": ("grau", "graus"), "oclock": "horas", "cents_join": " e ", "dot": "ponto",
           "money": {"€": ("euro", "euros"), "$": ("dólar", "dólares"), "£": ("libra", "libras")},
           "months": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro"
           .split()},
    "es": {"num": _es, "point": "coma", "minus": "menos", "to": "a", "by": "por", "and": "y", "plus": "más",
           "equals": "igual a", "at": "arroba", "about": "unos", "number": "número", "percent": "por ciento",
           "degrees": ("grado", "grados"), "oclock": "en punto", "cents_join": " con ", "dot": "punto",
           "money": {"€": ("euro", "euros"), "$": ("dólar", "dólares"), "£": ("libra", "libras")},
           "months": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
           .split()},
}

# unit: (en singular, en plural, pt, es); pt and es use one form (close enough for a spoken answer)
UNITS = {
    "TB": ("terabyte", "terabytes", "terabytes", "terabytes"),
    "GB": ("gigabyte", "gigabytes", "gigabytes", "gigabytes"),
    "MB": ("megabyte", "megabytes", "megabytes", "megabytes"),
    "KB": ("kilobyte", "kilobytes", "kilobytes", "kilobytes"),
    "TiB": ("terabyte", "terabytes", "terabytes", "terabytes"),
    "GiB": ("gigabyte", "gigabytes", "gigabytes", "gigabytes"),
    "MiB": ("megabyte", "megabytes", "megabytes", "megabytes"),
    "KiB": ("kilobyte", "kilobytes", "kilobytes", "kilobytes"),
    "GHz": ("gigahertz", "gigahertz", "gigahertz", "gigahercios"),
    "MHz": ("megahertz", "megahertz", "megahertz", "megahercios"),
    "kHz": ("kilohertz", "kilohertz", "kilohertz", "kilohercios"),
    "Hz": ("hertz", "hertz", "hertz", "hercios"),
    "ms": ("millisecond", "milliseconds", "milissegundos", "milisegundos"),
    "fps": ("frame per second", "frames per second", "frames por segundo", "fotogramas por segundo"),
    "FPS": ("frame per second", "frames per second", "frames por segundo", "fotogramas por segundo"),
    "RPM": ("RPM", "RPM", "rotações por minuto", "revoluciones por minuto"),
    "rpm": ("RPM", "RPM", "rotações por minuto", "revoluciones por minuto"),
    "dB": ("decibel", "decibels", "decibéis", "decibelios"),
    "W": ("watt", "watts", "watts", "vatios"),
    "km": ("kilometre", "kilometres", "quilómetros", "kilómetros"),
    "kg": ("kilo", "kilos", "quilos", "kilos"),
    "min": ("minute", "minutes", "minutos", "minutos"),
}
_UNIT_RX = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
_NUM = r"\d+(?:[.,]\d+)?"


class _Speller:
    def __init__(self, lang):
        self.lang = lang if lang in LANG else "en"
        self.w = LANG[self.lang]
        self.num = self.w["num"]

    def number(self, s, pairs=False):
        """A number as written ("61", "2.5", "1,5" in pt/es) in words."""
        s = s.strip()
        if re.fullmatch(r"\d+", s):
            n = int(s)
            if len(s) > 13:
                return " ".join(self.num(int(c)) for c in s)
            if pairs and self.lang == "en" and 1000 < n <= 9999 and n % 1000:
                return _en_pairs(n)                    # (years and model numbers: twenty twenty six, forty sixty)
            return self.num(n)
        whole, frac = re.split(r"[.,]", s, maxsplit=1)
        if self.lang != "en" and len(frac) <= 2 and not frac.startswith("0"):
            tail = self.num(int(frac))                 # (dois vírgula cinco, tres coma veinticinco)
        else:
            tail = " ".join(self.num(int(c)) for c in frac)
        return f"{self.number(whole)} {self.w['point']} {tail}"

    def noun(self, words):
        """Spanish shortens uno before a noun (veintiún grados, un euro)."""
        if self.lang != "es" or not words.endswith("uno"):
            return words
        return words[:-3] + ("ún" if words.endswith("tiuno") else "un")

    def amount(self, s):
        return 1 if re.fullmatch(r"0*1", s) else 2

    def unit(self, s, unit):
        en1, en2, pt, es = UNITS[unit]
        word = {"en": en1 if self.amount(s) == 1 else en2, "pt": pt, "es": es}[self.lang]
        return f"{self.noun(self.number(s))} {word}"

    def money(self, sym, s):
        one, many = self.w["money"][sym]
        whole, _, cents = s.replace(",", ".").partition(".")
        out = f"{self.noun(self.number(whole))} {one if whole.lstrip('0') == '1' else many}"
        if cents and int(cents.ljust(2, "0")[:2]):
            out += self.w["cents_join"] + self.num(int(cents.ljust(2, "0")[:2]))
        return out

    def date(self, y, mo, d):
        month = self.w["months"][mo - 1]
        if self.lang == "en":
            return f"{month} {_en_ordinal(d)}, {self.number(str(y), pairs=True)}"
        return f"{self.num(d)} de {month} de {self.num(y)}"

    def time(self, h, m):
        h, m = int(h), int(m)
        if self.lang == "en":
            if m == 0:
                return f"{_en(h)} o'clock" if h <= 12 else f"{_en(h)} hundred"
            return f"{_en(h)} {'oh ' + _en(m) if m < 10 else _en(m)}"
        if m == 0:
            return f"{self.num(h)} {self.w['oclock']}"
        return f"{self.num(h)} {self.w['and']} {self.num(m)}"


def _path_name(m):
    """A file path as a voice says it: only its last part, in words ("headphones-poem.txt" -> "headphones poem")."""
    name = m.group().rstrip("/").rsplit("/", 1)[-1]
    name = re.sub(r"(?<=.)\.[A-Za-z0-9]{1,5}$", "", name)
    return re.sub(r"[._-]+", " ", name).strip() or m.group()


def normalize(text, lang="en"):
    """`text` with every number, unit and stray symbol in words of `lang` (en, pt or es)."""
    sp = _Speller(lang)
    w = sp.w
    t = text.replace("\u00a0", " ").replace("\u202f", " ")
    # file paths (~/.config/x, /tmp/a/b/notes.txt): just the name; a whole path read out is noise
    t = re.sub(r"(?<![\w/:])(?:~|\.{1,2})?(?:/[\w.@+-]*[\w@+-]){2,}/?", _path_name, t)
    # separators: 1,234 (en) / 1.234 and 1 234 (pt, es)
    if sp.lang == "en":
        t = re.sub(r"\b\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m.group().replace(",", ""), t)
    else:
        t = re.sub(r"\b\d{1,3}(?:\.\d{3})+(?![\d.])", lambda m: m.group().replace(".", ""), t)
        t = re.sub(r"\b\d{1,3}(?: \d{3})+\b", lambda m: m.group().replace(" ", ""), t)
    # dates: 2026-12-05
    t = re.sub(r"\b(\d{4})-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b",
               lambda m: sp.date(int(m.group(1)), int(m.group(2)), int(m.group(3))), t)
    # versions: 6.8.1
    t = re.sub(r"\b\d+(?:\.\d+){2,}\b", lambda m: f" {w['dot']} ".join(sp.number(p) for p in m.group().split(".")), t)
    # times: 14:30, 9:05
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", lambda m: sp.time(m.group(1), m.group(2)), t)
    # money: €12.50, 12,50 €, $5
    t = re.sub(rf"([€$£])\s?({_NUM})", lambda m: sp.money(m.group(1), m.group(2)), t)
    t = re.sub(rf"({_NUM})\s?([€$£])", lambda m: sp.money(m.group(2), m.group(1)), t)
    # ~5 (about), #3 (number three)
    t = re.sub(r"~\s*(?=\d)", w["about"] + " ", t)
    t = re.sub(r"#(?=\d)", w["number"] + " ", t)
    # ranges and sizes (5-10, 2560x1440), then negatives (-5)
    t = re.sub(r"(?<=\d)\s?[–-]\s?(?=\d)", f" {w['to']} ", t)
    t = re.sub(r"\b(\d{3,4})\s?[x×]\s?(\d{3,4})\b", lambda m: f"{sp.number(m.group(1), pairs=True)} {w['by']} "
               f"{sp.number(m.group(2), pairs=True)}", t)                    # (resolutions: twenty five sixty)
    t = re.sub(r"(?<=\d)\s?[x×]\s?(?=\d)", f" {w['by']} ", t)
    t = re.sub(r"(?<![\w.,])[-−](?=\d)", w["minus"] + " ", t)
    # model numbers read in pairs (RTX 4060, RX 7900); other numbers are plain cardinals
    if sp.lang == "en":
        t = re.sub(r"\b([A-Z]{2,}[- ]?)(\d{4})\b", lambda m: m.group(1) + _en_pairs(int(m.group(2)))
                   if int(m.group(2)) % 1000 else m.group(), t)
    # percent, degrees, units
    t = re.sub(rf"({_NUM})\s?%", lambda m: f"{sp.number(m.group(1))} {w['percent']}", t)
    t = re.sub(rf"({_NUM})\s?°(?:\s?([CF])\b)?", lambda m: f"{sp.noun(sp.number(m.group(1)))} "
               f"{w['degrees'][sp.amount(m.group(1)) - 1]}" + (" Fahrenheit" if m.group(2) == "F" else ""), t)
    t = re.sub(rf"({_NUM})\s?({_UNIT_RX})\b", lambda m: sp.unit(m.group(1), m.group(2)), t)
    # ordinals (English): 1st, 22nd
    if sp.lang == "en":
        t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: _en_ordinal(int(m.group(1))), t)
    # decimals, then whole numbers (years in pairs: nineteen ninety, twenty twenty six)
    dec = r"\d+\.\d+" if sp.lang == "en" else r"\d+[.,]\d+"
    t = re.sub(rf"\b{dec}\b", lambda m: sp.number(m.group()), t)
    t = re.sub(r"\d+", lambda m: sp.number(m.group(), pairs=1900 <= int(m.group()[:5]) <= 2099), t)
    # symbols a voice can't say
    t = re.sub(r"\s*&\s*", f" {w['and']} ", t)
    t = re.sub(r"(?<=\s)\+(?=\s)", w["plus"], t)
    t = re.sub(r"(?<=\s)=(?=\s)", w["equals"], t)
    t = re.sub(r"(?<=\w)@(?=\w)", f" {w['at']} ", t)
    t = re.sub(r"(?<=\w)/(?=\w)", " ", t)
    t = t.replace("°", "")
    return re.sub(r"[ \t]+", " ", t).strip()
