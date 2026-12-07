"""Text between the model and the voice (stdlib only, so tests run anywhere): cutting the streamed answer into
sentences the TTS can start on early, cleaning what a voice can't say, and reading a spoken yes or no."""
import difflib
import re
import unicodedata

_END = re.compile(r"([.!?…]+[\"')\]]*)(\s+)")
_MD = [
    (re.compile(r"```.*?```", re.S), " "),                    # code blocks: never read out
    (re.compile(r"`([^`]*)`"), r"\1"),
    (re.compile(r"!\[[^\]]*\]\([^)]*\)"), " "),               # images
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),            # links: their text
    (re.compile(r"https?://\S+"), "a link"),
    (re.compile(r"^\s{0,3}#{1,6}\s*", re.M), ""),             # headings
    (re.compile(r"^\s*[-*•]\s+", re.M), ""),             # bullets
    (re.compile(r"^\s*\d+[.)]\s+", re.M), ""),                # numbered lists
    (re.compile(r"(\*\*|__|\*|_)(\S[^*_]*?\S|\S)\1"), r"\2"),  # bold / italics
    (re.compile(r"\s*—\s*"), ", "),                     # em dashes read better as pauses
]


def speakable(text):
    """`text` as a voice should say it: no markdown, code, URLs or stray symbols (numbers are norm.py's)."""
    for rx, rep in _MD:
        text = rx.sub(rep, text)
    text = re.sub(r"~(?!\s*\d)", "", text)                  # (~5 and #3 stay: norm.py says them per language)
    text = re.sub(r"#(?!\d)|[*|<>{}\[\]^\\]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class Splitter:
    """Feed streamed text; get back whole sentences as soon as each one ends. The first piece may be cut at a
    comma once it's long enough, so the voice starts sooner."""

    def __init__(self, first_min=48, max_len=240):
        self.buf = ""
        self.first = True
        self.first_min = first_min
        self.max_len = max_len

    def feed(self, text):
        self.buf += text
        out = []
        while True:
            piece = self._cut()
            if not piece:
                break
            out.append(piece)
        return out

    def _cut(self):
        m = _END.search(self.buf)
        if "\n" in self.buf and (not m or self.buf.index("\n") < m.end()):
            i = self.buf.index("\n") + 1
        elif m:
            i = m.end()
        elif self.first and len(self.buf) >= self.first_min and ", " in self.buf[self.first_min // 2:]:
            i = self.buf.rindex(", ") + 2
        elif len(self.buf) >= self.max_len:
            i = self.buf.rfind(" ", 0, self.max_len) + 1 or self.max_len
        else:
            return None
        piece, self.buf = self.buf[:i], self.buf[i:]
        piece = speakable(piece)
        if piece:
            self.first = False
        return piece or self._cut()

    def flush(self):
        piece, self.buf = speakable(self.buf), ""
        return [piece] if piece else []


_YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok(ay)?|go( ahead)?|do it|please do|confirm(ed)?|affirmative|"
                  r"absolutely|of course|alright|all right|sim|pode|claro|vai|s[ií]|dale|venga|vale)\b", re.I)
_NO = re.compile(r"\b(no|nope|don'?t|do not|stop|cancel|wait|hold on|never ?mind|n[aã]o|para)\b", re.I)


def is_yes(text):
    """A spoken confirmation: starts with a yes and takes nothing back. Anything else counts as no."""
    t = (text or "").strip()
    return bool(_YES.search(t)) and not _NO.search(t)


_GREETING = {"hey", "hay", "he", "a", "hi", "ok", "okay", "oi", "ei", "oh",
             "oye", "oiga", "hola", "ola", "ey", "eh", "o", "ao"}       # (Oye, Hola, Olá, Ó as the recognizer writes)


def _fold(s):
    """`s` without accents ("Ramón" -> "Ramon")."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def _bare(word):
    """A word as letters only, lower case, without accents ("Neutríno," -> "neutrino")."""
    return re.sub(r"\W", "", _fold(word)).lower()


def wakeish(word, name="Jarvis"):
    """A word that sounds like the wake phrase as the recognizer mangles it (Hearvis, Javiers, A, Hey)."""
    w = _bare(word)
    return bool(w) and (w in _GREETING or difflib.SequenceMatcher(None, w, _bare(name)).ratio() >= 0.6)


# Recognizer and pronunciation variants of "Neutrino" that generic phonetic folding can't reach (under 25 total).
NEUTRINO_VARIANTS = {
    "en": (
        "new tree know",    # ("know" = "no": 3-word English split of new-tree-no)
        "know trino",       # ("know" homophone for "no"/"neu")
        "now trino",        # (diphthong split "now" + "trino")
        "you trino",        # (dropped initial n into "you" + "trino")
    ),
    "es": (
        "neotrino",         # (Spanish "eu" heard as "eo", also "neo trino")
        "no treno",         # (Spanish "eu" -> "o" and "i" -> "e", seen on Nemotron STT)
        "netreno",          # (unstressed "eu" -> "e" and "i" -> "e")
        "no drino",         # (Spanish "eu" -> "o" + tapped tr -> dr, also "nodrino")
        "niotrino",         # ("eu" -> "io", also "nio trino")
    ),
    "pt": (
        "han o trino",      # (journal transcript: greeting + nasal onset fused with reduced nɐw-trinu)
        "on the trino",     # (Nemotron STT on Portuguese "Ó Neutrino": reduced onset + dental)
        "nao trino",        # (Portuguese nɐw heard as "não" + "trino")
        "noitrino",         # (EP diphthong "eu" heard as "oi", also "noi trino")
        "meotrino",         # (nasal n -> m + "eu" -> "eo", also "meo trino")
    ),
}
_JARVIS_VARIANTS = frozenset(("travis", "service"))     # (what the Jarvis wake regex always accepted)
_DIMINUTIVE = re.compile(r"^(.{4,}?)(?:[cz]?inh|[cz]?it)[oa]$")


def _phonetic(s):
    """En/es/pt phonetic key for `s`: accents/punctuation dropped, ph->f, c/k/qu, b/v, z/s, silent h,
    eu/ew/oo/iu/yu->u, doubled letters collapsed, and final a/e/o/u levelled to o."""
    s = re.sub(r"[^a-z0-9]", "", _fold(s.lower().replace("ç", "s")))
    if not s:
        return ""
    s = s.replace("ph", "f")
    s = re.sub(r"qu?", "k", s)
    s = re.sub(r"c(?=[eiy])", "s", s)
    s = s.replace("c", "k").replace("v", "b").replace("z", "s").replace("h", "")
    s = re.sub(r"(?:eu|ew|oo|iu|yu)", "u", s)
    s = re.sub(r"(.)\1+", r"\1", s.replace("y", "i"))
    return s[:-1] + "o" if len(s) >= 3 and s[-1] in "aeou" else s


def _edit_distance(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _variant_key(s):
    k = _bare(s)
    return k[:-1] + "o" if len(k) >= 3 and k[-1] in "aeou" else k


_NEUTRINO_KEYS = frozenset(_variant_key(v) for vs in NEUTRINO_VARIANTS.values() for v in vs)


def _name_score(joined_raw, joined_bare, target_key, variants):
    """How closely a candidate span matches `target_key` (0..1; >= 0.8 counts as the name)."""
    if not joined_bare:
        return 0.0
    if joined_bare in variants or _variant_key(joined_bare) in variants:
        return 0.99                                     # (table hit; yields to an overlapping 1.0 exact match)
    forms = [joined_raw]
    m = _DIMINUTIVE.match(joined_bare)                  # (-inho/-inha/-ito/-ita diminutives, with/without final vowel)
    if m:
        stem = m.group(1)
        forms.extend((stem, stem + "o"))
    best = 0.0
    for f in forms:
        sk = _phonetic(f)
        if len(sk) < 3:
            continue
        score = 1.0 - _edit_distance(sk, target_key) / max(len(sk), len(target_key))
        if score > best:
            best = score
    return best


def name_span(transcript: str, name: str) -> tuple[int, int] | None:
    """Span `(i, j)` in `transcript.split()` whose 1..3 words sound like `name` (punctuation, case and accents
    ignored), preferring the earliest match (and the highest-scoring / shortest span among overlaps); None when
    nothing matches."""
    if not transcript or not name:
        return None
    words = transcript.split()
    target_bare, target_key = _bare(name), _phonetic(name)
    if not words or len(target_key) < 3:
        return None
    variants = (_NEUTRINO_KEYS if target_bare == "neutrino"
                else _JARVIS_VARIANTS if target_bare == "jarvis" else frozenset())
    bare = [_bare(w) for w in words]
    max_n = max(3, len(name.split()))
    hits = []
    for i in range(len(words)):
        if not bare[i]:
            continue
        for n in range(1, min(max_n, len(words) - i) + 1):
            if not bare[i + n - 1]:
                continue
            sc = _name_score("".join(words[i:i + n]), "".join(bare[i:i + n]), target_key, variants)
            if sc >= 0.8:
                hits.append((i, i + n, sc))
    if not hits:
        return None
    cluster, end = [hits[0]], hits[0][1]
    for h in hits[1:]:
        if h[0] < end:
            cluster.append(h)
            end = max(end, h[1])
        else:
            break
    best = max(cluster, key=lambda h: (h[2], -(h[1] - h[0]), -h[0]))
    return (best[0], best[1])


def words_after(tokens, timestamps, t, name="Jarvis", slack=0.3, named=False):
    """The transcript from the streaming recognizer's tokens (" He", "y", " Ja", "r", ...), keeping only the words
    that began at or after `t` seconds (the wake). Words just after it that sound like the wake phrase go too:
    the recognizer sometimes times a word a little late.
    named: the keyword spotter woke it, which hears a name a moment AFTER it was said, so the request may have
    begun before `t`: the cut goes right after the name span (name_span) starting before `t`, else 0.8 s before
    `t`."""
    words = []
    for tok, ts in zip(tokens, timestamps):
        if tok.startswith(" ") or not words:
            words.append([ts, tok])
        else:
            words[-1][1] += tok
    if named:
        clean = [(ts, part) for ts, w in words for part in w.split()]
        before = sum(1 for ts, _ in clean if ts < t)
        extra = max(3, len((name or "").split())) - 1
        span = name_span(" ".join(w for _, w in clean[:before + extra]), name)
        kept = clean[span[1]:] if span and span[0] < before else [x for x in clean if x[0] >= t - 0.8]
        return " ".join(w for _, w in kept)
    kept = [(ts, w) for ts, w in words if ts >= t and w.strip()]
    while kept and kept[0][0] < t + slack and wakeish(kept[0][1], name):
        kept.pop(0)
    return "".join(w for _, w in kept).strip()


def _greeting_prefix(words):
    """True when `words` before the name are empty or a spoken greeting ("Hey", "O la", "Okay")."""
    bare = [_bare(w) for w in words if _bare(w)]
    if not bare:
        return True
    if len(bare) <= 2 and all(w in _GREETING for w in bare):
        return True
    return len(bare) == 2 and "".join(bare) in _GREETING


def strip_wake(text, name="Jarvis"):
    """The transcript without the wake phrase at its start ("Hey Jarvis, what's ..." -> "what's ..."). Any other
    name goes too, with or without a greeting (English, Spanish or Portuguese: "Oye", "Olá", "Ó"), also as the
    recognizer splits or bends it ("New Trino", "Han o trino", "Neutrina", "Nutrino", "O la neutrino")."""
    t = (text or "").strip()
    words = t.split()
    span = name_span(t, name) if name else None
    if span and _greeting_prefix(words[:span[0]]):
        rest = " ".join(words[span[1]:])
        return re.sub(r"^[,.:;—–-]+\s*", "", rest).strip()
    return t


# ---------------------------------------------------------------- a name as the keyword spotter's wake word
def pronounce(word, lexicon, depth=0):
    """`word`'s pronunciation in ARPAbet phones from `lexicon` (WORD -> "N UW0 T R IY1 N OW0"); a word it lacks
    is built from dictionary words it's made of ("SKYNETBOT" = SKY + NET + BOT). None when it can't be."""
    w = re.sub(r"[^A-Za-z']", "", word).upper()
    if w in lexicon:
        return lexicon[w]
    if depth < 3:
        for i in range(len(w) - 2, 1, -1):              # (the longest known first part; no single letters)
            rest = lexicon.get(w[:i]) and pronounce(w[i:], lexicon, depth + 1)
            if rest and len(w) - i >= 2:
                return f"{lexicon[w[:i]]} {rest}"
    return None


def phone_variants(phones):
    """A pronunciation plus the close ones people say: the first unstressed vowel stressed (names get leaned on),
    "nyoo" for "noo" after N/T/D/S (British), a first unstressed vowel before the stress swallowed into a schwa
    (said fast after a greeting: "Olá, n'trino"), and an intervocalic tr/dr tapped into D (Spanish/Portuguese)."""
    ps = phones.split()
    out = [ps]
    for i, p in enumerate(ps):
        if p[-1] == "0":
            out.append(ps[:i] + [p[:-1] + "1"] + ps[i + 1:])
            break
    for v in list(out):
        if len(v) > 1 and v[0] in ("N", "T", "D", "S") and v[1].startswith("UW"):
            out.append(v[:1] + ["Y"] + v[1:])
    first = next((i for i, p in enumerate(ps) if p[-1] in "012"), None)
    if first is not None and ps[first][-1] == "0" and any(p[-1] == "1" for p in ps[first + 1:]):
        out.append(ps[:first] + ["AH0"] + ps[first + 1:])
    base = out[1] if first is not None and ps[first][-1] == "0" and len(out) > 1 else ps
    for i in range(1, len(base) - 2):
        if base[i - 1][-1] in "012" and base[i] in ("T", "D") and base[i + 1] == "R" and base[i + 2][-1] in "012":
            out.append(base[:i] + ["D"] + base[i + 2:])
            break
    seen = []
    for v in out:
        if " ".join(v) not in seen:
            seen.append(" ".join(v))
    return seen


# The name said the Spanish or Portuguese way. The spotter knows only English phones (ARPAbet), so the spelling
# is read as Spanish or Portuguese and written in the phones its English ear hears (measured on Supertonic's es/pt
# voices, 2026-12-07): "eu" and "ou" come out as the British "oh" (OW), the first syllable leans (names get called),
# a tapped r after t or d fuses into a D ("neutrino" = N OW1 D IY1 N OW0) or keeps a dental t (TH R), between
# vowels it's an English flap (D), and a weak final o is heard as OW, never UW.
_VOWELS = "aeiouáéíóúàâêôãõü"
_SOUND = {"b": "B", "c": "K", "ç": "S", "d": "D", "f": "F", "g": "G", "h": "", "j": "HH", "k": "K", "l": "L",
            "m": "M", "n": "N", "ñ": "N Y", "p": "P", "q": "K", "s": "S", "t": "T", "v": "B", "w": "W", "x": "K S",
            "y": "Y", "z": "S"}
_SOUND_PT = {"j": "ZH", "v": "V", "x": "SH", "z": "Z"}
_PAIRS = {"ai": "AY", "au": "AW", "ei": "EY", "eu": "OW", "oi": "OY", "ou": "OW", "ui": "W IY", "iu": "Y UW"}


def _is_vowel(ch):
    return bool(ch) and ch in _VOWELS


def _spell(word, lang):
    """`word`'s sounds by its spelling: ("V", vowel, letter as written), ("C", phone) and ("TAP",) for a tapped r."""
    w, pt, out, i = word.lower(), lang == "pt", [], 0
    pairs = {"ch": "SH" if pt else "CH", "ll": "L" if pt else "Y", "rr": "R", "ph": "F", "gü": "G W"}
    if pt:
        pairs.update(lh="L Y", nh="N Y")
    while i < len(w):
        c, nx = w[i], w[i + 1:i + 2]
        if _is_vowel(c) or (c == "y" and not _is_vowel(nx)):
            out.append(("V", "i" if c == "y" else _fold(c), c))
            if pt and c in "ãõ" and nx in ("o", "e"):         # (ão, ãe, õe: one nasal syllable)
                out.append(("V", "u" if nx == "o" else "i", "~"))
                i += 1
            i += 1
            continue
        if w[i:i + 2] in ("qu", "gu") and _fold(w[i + 2:i + 3]) in ("e", "i"):     # (the u is silent)
            out.append(("C", "K" if c == "q" else "G"))
            i += 2
            continue
        if w[i:i + 2] in pairs:
            out += [("C", p) for p in pairs[w[i:i + 2]].split()]
            i += 2
            continue
        i += 1
        front = _fold(nx) in ("e", "i", "y")
        if c == "r":
            trill = not out or out[-1] in (("C", "N"), ("C", "L"), ("C", "S"), ("C", "Z"))
            out.append(("TAP",) if not trill and (out[-1][0] == "C" or _is_vowel(nx)) else ("C", "R"))
            continue
        if c == "c" and front:
            p = "S"
        elif c == "g" and front:
            p = "ZH" if pt else "HH"
        elif c == "s" and pt and out and out[-1][0] == "V" and _is_vowel(nx):
            p = "Z"
        elif c == "s" and pt and not nx:
            p = "SH"
        else:
            p = (_SOUND_PT if pt else {}).get(c, _SOUND.get(c, ""))
        out += [("C", q) for q in p.split()]
    return out


def _weak(v):
    return v[1] in ("i", "u") and v[2] not in ("í", "ú")


def _syllables(sounds):
    """The vowels grouped by syllable: an unaccented i or u joins the vowel next to it (diphthongs)."""
    out, cur = [], None
    for s in sounds:
        if s[0] != "V":
            cur = None
        elif cur and len(cur) < 3 and (_weak(s) or _weak(cur[-1])) and not (len(cur) == 2 and not _weak(s)):
            cur.append(s)
        else:
            cur = [s]
            out.append(cur)
    return out


def _stress(word, syllables, lang):
    """Which syllable carries the stress: an accent mark's, else the spelling rules of the language."""
    for marks in ("áéíóúâêô", "ãõ" if lang == "pt" else ""):
        for k, syl in enumerate(syllables):
            if marks and any(v[2] in marks for v in syl):
                return k
    if len(syllables) < 2:
        return 0
    f = _fold(word.lower())
    penult = re.search(r"([aeo]s?|am|em|ens)$", f) if lang == "pt" else f[-1] in "aeiouns"
    return len(syllables) - (2 if penult else 1)


def _syllable(syl, stressed, digit, lang):
    vs, lead = list(syl), []
    while len(vs) > 1 and _weak(vs[0]) and not _weak(vs[1]):
        lead.append("Y" if vs[0][1] == "i" else "W")
        vs = vs[1:]
    v = vs[0]
    quality = {"a": "AA", "e": "EH", "i": "IY", "o": "OW", "u": "UW"}[v[1]]
    if lang == "pt":
        quality = {"ó": "AO", "ê": "EY", "â": "AH"}.get(v[2], quality)
        if not stressed and v[1] in ("a", "e"):
            quality = "AH" if v[1] == "a" else "IH"
    pair = "".join(x[1] for x in vs[:2])
    glide = (["Y" if vs[1][1] == "i" else "W"] if len(vs) > 1 else [])
    ph = _PAIRS[pair].split() if pair in _PAIRS else [quality] + glide
    nasal = ["N"] if lang == "pt" and any(x[2] in ("ã", "õ") for x in vs) else []
    return lead + [p + digit if p[0] in "AEIOU" else p for p in ph] + nasal


def spelled_readings(word, lang):
    """`word` read as Spanish ("es") or Portuguese ("pt") spelling, as the spotter's English ear hears it: the
    phones with a tapped r as a flap, with a dental t, and as written (no duplicates); [] when it has no vowel."""
    sounds = _spell(word, lang)
    syllables = _syllables(sounds)
    if not syllables:
        return []
    stress = _stress(word, syllables, lang)
    out = []
    for tap in ("flap", "dental", "written"):
        ps, k, i = [], 0, 0
        while i < len(sounds):
            s = sounds[i]
            if s[0] == "V":
                lean = k == stress or (k == 0 and stress > 0)
                ps += _syllable(syllables[k], k == stress, "1" if lean else "0", lang)
                i += len(syllables[k])
                k += 1
                continue
            i += 1
            if s[0] == "C":
                ps.append(s[1])
                continue
            after = ps[-1] if ps and ps[-1][-1] not in "012" else None       # (the consonant before it)
            if tap == "flap" and after in ("T", "D"):
                ps[-1] = "D"
            elif tap == "dental" and after in ("T", "D"):
                ps[-1:] = ["TH" if after == "T" else "DH", "R"]
            else:
                ps.append("D" if tap == "flap" and not after else "R")
        line = " ".join(ps)
        if line not in out:
            out.append(line)
    return out


def keyword_lines(name, lexicon, most=8):
    """The keyword spotter's lines for `name`, all labelled with it: the English ways to say it from the
    dictionary (at most `most`), then its Spanish and Portuguese readings; empty when it can't be pronounced."""
    words = re.findall(r"(?:[^\W\d_]|')+", name)          # (any letters: the readings need the accents)
    prons = [pronounce(_fold(w), lexicon) for w in words]
    lines = []
    if words and all(prons):
        combos = [[]]
        for pron in prons:
            combos = [c + [v] for c in combos for v in phone_variants(pron)][:most]
        lines = [" ".join(c) for c in combos]
    for lang in ("es", "pt"):
        readings = [spelled_readings(w, lang) for w in words]
        if words and all(readings):
            for k in range(max(len(r) for r in readings)):
                line = " ".join(r[min(k, len(r) - 1)] for r in readings)
                if line not in lines:
                    lines.append(line)
    label = re.sub(r"[^A-Z]", "_", _fold(name).upper())
    return [f"{line} @{label}" for line in lines]


# the most common words of each language the voice speaks, and letters only one of them uses
_WORDS = {
    "en": set("the a an and or is are was were be been it it's its i i'm you you're your my me we our they he she "
              "this that what which who how why where when do does did don't can can't could would will won't to of "
              "in on at for with from not no yes just there here have has had about".split()),
    "es": set("el la los las un una unos unas y o es son era fue que de del en por para con sin no sí se lo le les "
              "me te mi tu su sus yo tú él ella nosotros ustedes usted esto esta este eso esa ese aquí allí qué cómo "
              "dónde cuándo por qué porque pero muy más ya también hay está están estoy puedes puedo hacer tengo "
              "tiene hola gracias bien ahora todo nada algo cuál quién".split()),
    "pt": set("o a os as um uma uns umas e ou é são era foi que de do da dos das em no na nos nas por para com sem "
              "não sim se lhe me te meu minha teu tua seu sua eu tu ele ela nós você vocês isto isso este esta esse "
              "essa aqui ali o que como onde quando porque mas muito mais já também há está estão estou podes posso "
              "fazer tenho tem olá obrigado obrigada bem agora tudo nada algo qual quem ao à".split()),
}
_LETTERS = {"es": "ñ¿¡", "pt": "ãõçâêô"}


def guess_language(text, default="en"):
    """Which of English, Spanish and Portuguese `text` is in ("en", "es", "pt"), or `default` when it can't tell
    (a sentence too short or too mixed to say)."""
    low = (text or "").lower()
    words = re.findall(r"[a-zà-öø-ÿ']+", low)
    score = {lang: sum(w in vocab for w in words) for lang, vocab in _WORDS.items()}
    for lang, letters in _LETTERS.items():
        score[lang] += 2 * sum(low.count(c) for c in letters)
    best = max(score, key=score.get)
    others = max(v for k, v in score.items() if k != best)
    return best if score[best] > others and (score[best] >= 2 or others == 0) else default
