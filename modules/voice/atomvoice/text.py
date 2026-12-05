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


def words_after(tokens, timestamps, t, name="Jarvis", slack=0.3):
    """The transcript from the streaming recognizer's tokens (" He", "y", " Ja", "r", ...), keeping only the words
    that began at or after `t` seconds (the wake). Words just after it that sound like the wake phrase go too:
    the recognizer sometimes times a word a little late."""
    words = []
    for tok, ts in zip(tokens, timestamps):
        if tok.startswith(" ") or not words:
            words.append([ts, tok])
        else:
            words[-1][1] += tok
    kept = [(ts, w) for ts, w in words if ts >= t and w.strip()]
    while kept and kept[0][0] < t + slack and wakeish(kept[0][1], name):
        kept.pop(0)
    return "".join(w for _, w in kept).strip()


_WAKE = re.compile(r"^\W*((hey|hi|ok(ay)?|oi|ei)\W+)?(jarvis|j\.?a\.?r\.?v\.?i\.?s|travis|service)\b\W*", re.I)


def strip_wake(text, name="Jarvis"):
    """The transcript without the wake phrase at its start ("Hey Jarvis, what's ..." -> "what's ...")."""
    t = _WAKE.sub("", text or "", count=1)
    if name and name.lower() != "jarvis":
        t = re.sub(rf"^\W*((hey|hi|ok(ay)?)\W+)?{re.escape(name)}\b\W*", "", t, count=1, flags=re.I)
    return t.strip()
