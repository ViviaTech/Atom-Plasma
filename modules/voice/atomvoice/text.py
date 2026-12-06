"""Text between the model and the voice (stdlib only, so tests run anywhere): cutting the streamed answer into
sentences the TTS can start on early, cleaning what a voice can't say, and reading a spoken yes or no."""
import difflib
import re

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


_GREETING = {"hey", "hay", "he", "a", "hi", "ok", "okay", "oi", "ei"}


def wakeish(word, name="Jarvis"):
    """A word that sounds like the wake phrase as the recognizer mangles it (Hearvis, Javiers, A, Hey)."""
    w = re.sub(r"\W", "", word).lower()
    return bool(w) and (w in _GREETING or difflib.SequenceMatcher(None, w, name.lower()).ratio() >= 0.6)


def _like_name(said, name):
    said, name = re.sub(r"\W", "", said).lower(), re.sub(r"\W", "", name).lower()
    return len(said) >= 3 and difflib.SequenceMatcher(None, said, name).ratio() >= 0.7


def words_after(tokens, timestamps, t, name="Jarvis", slack=0.3, named=False):
    """The transcript from the streaming recognizer's tokens (" He", "y", " Ja", "r", ...), keeping only the words
    that began at or after `t` seconds (the wake). Words just after it that sound like the wake phrase go too:
    the recognizer sometimes times a word a little late.
    named: the keyword spotter woke it, which hears a name a moment AFTER it was said, so the request may have
    begun before `t`: the cut goes right after the last word before `t` that sounds like the name (or two words
    heard for it: "New Trino"), else 0.8 s before `t`."""
    words = []
    for tok, ts in zip(tokens, timestamps):
        if tok.startswith(" ") or not words:
            words.append([ts, tok])
        else:
            words[-1][1] += tok
    if named:
        cut = None
        for i, (ts, w) in enumerate(words):
            if ts >= t:
                break
            if _like_name(w, name):
                cut = i + 1
            elif i + 1 < len(words) and _like_name(w + words[i + 1][1], name):
                cut = i + 2
        kept = words[cut:] if cut is not None else [x for x in words if x[0] >= t - 0.8]
        return "".join(w for _, w in kept if w.strip()).strip()
    kept = [(ts, w) for ts, w in words if ts >= t and w.strip()]
    while kept and kept[0][0] < t + slack and wakeish(kept[0][1], name):
        kept.pop(0)
    return "".join(w for _, w in kept).strip()


_WAKE = re.compile(r"^\W*((hey|hi|ok(ay)?|oi|ei)\W+)?(jarvis|j\.?a\.?r\.?v\.?i\.?s|travis|service)\b\W*", re.I)


def strip_wake(text, name="Jarvis"):
    """The transcript without the wake phrase at its start ("Hey Jarvis, what's ..." -> "what's ..."). Any other
    name goes too, with or without a greeting, also as the recognizer splits or bends it ("New Trino", "Neutrina")."""
    t = _WAKE.sub("", text or "", count=1)
    if name and name.lower() != "jarvis":
        t = re.sub(rf"^\W*((hey|hi|ok(ay)?)\W+)?{re.escape(name)}\b\W*", "", t, count=1, flags=re.I)
        words = re.findall(r"\S+", t)
        lead = 1 if words and re.sub(r"\W", "", words[0]).lower() in _GREETING else 0
        target = re.sub(r"\W", "", name).lower()
        for n in (1, 2):                                 # (or two words heard for one name: "new trino")
            said = "".join(re.sub(r"\W", "", w).lower() for w in words[lead:lead + n])
            if len(words) >= lead + n and said and difflib.SequenceMatcher(None, said, target).ratio() >= 0.75:
                t = " ".join(words[lead + n:])
                break
    return t.strip()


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
    and "nyoo" for "noo" after N/T/D/S (British)."""
    ps = phones.split()
    out = [ps]
    for i, p in enumerate(ps):
        if p[-1] == "0":
            out.append(ps[:i] + [p[:-1] + "1"] + ps[i + 1:])
            break
    for v in list(out):
        if len(v) > 1 and v[0] in ("N", "T", "D", "S") and v[1].startswith("UW"):
            out.append(v[:1] + ["Y"] + v[1:])
    seen = []
    for v in out:
        if " ".join(v) not in seen:
            seen.append(" ".join(v))
    return seen


def keyword_lines(name, lexicon, most=8):
    """The keyword spotter's lines for `name` (each a way to say it in phones, all labelled with the name); empty
    when a word of it can't be pronounced."""
    words = re.findall(r"[A-Za-z']+", name)
    prons = [pronounce(w, lexicon) for w in words]
    if not words or not all(prons):
        return []
    combos = [[]]
    for pron in prons:
        combos = [c + [v] for c in combos for v in phone_variants(pron)][:most]
    label = re.sub(r"[^A-Za-z]", "_", name).upper()
    return [" ".join(c) + f" @{label}" for c in combos]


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
