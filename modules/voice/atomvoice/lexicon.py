"""Kokoro reads English through a pronunciation lexicon and silently skips any word it lacks: "Jarvis", "config",
"what's", "apps", "GPU" (stdlib only, so tests run anywhere).

A missing word gets a pronunciation built from what the lexicon has: plurals, possessives and contractions from
their base word, acronyms letter by letter, compounds from their parts (github = git + hub), a short list of
names, and a letter-to-sound guess for the rest. New ones go to an extra lexicon file that the voice reloads, so
each is learned once. If that reload fails the sentence uses a stand-in it can say ("G P U", "app").
"""
import re
from pathlib import Path

# word: its parts, each a word the lexicon knows or /raw phonemes/ (tokens both dialects share)
NAMES = {
    "jarvis": "jar /v ɪ s/",
    "config": "con fig", "configs": "con figs",
    "spotify": "spot /ɪ f I/",
    "firefox": "fire fox",
    "wifi": "wi-fi",
    "github": "git hub", "gitlab": "git lab",
    "hyprland": "hyper land", "wayland": "way land",
    "cachyos": "catchy o s",
    "pipewire": "pipe wire", "wireplumber": "wire plumber",
    "plasmashell": "plasma shell",
    "krohnkite": "/k ɹ/ own kite",
    "kwin": "k win",
    "tailscale": "tail scale",
    "genshin": "/ɡ ˈ ɛ n/ shin",
    "nemotron": "/n ˈ ɛ m ə/ tron",
    "pacman": "pack man",
    "flatpak": "flat pack",
    "systemd": "system d",
    "sudo": "sue doe",
    "youtube": "you tube",
    "quadcast": "quad cast",
    "hyperx": "hyper x",
    "asus": "/ˈ A/ sue /s/",
    "clawd": "clawed",
    "lutris": "loo /t ɹ ɪ s/",
    "vscode": "v s code",
    "chatgpt": "chat g p t",
    "openai": "open a i",
}

VOWELS = set("AIOQWYaeiouæɑɐɒɔəɚɛɜɪʊʌᵊᵻ")
VOICELESS = {"p", "t", "k", "f", "θ", "s", "ʃ", "ʧ"}
SIBILANTS = {"s", "z", "ʃ", "ʒ", "ʧ", "ʤ"}
MARKS = {"ˈ", "ˌ", "ː"}

# whole words, with inner apostrophes and hyphens (what's, wi-fi), as the TTS splits them
WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*(?:-[A-Za-z]+(?:['’][A-Za-z]+)*)*")

# contraction: (sound after a vowel, after a consonant, the stand-in's word)
CONTRACTIONS = {"'ll": ("l", "ᵊ l", "will"), "'d": ("d", "ə d", "would"), "'re": ("ə", "ə", "are"),
                "'ve": ("v", "ə v", "have"), "'m": ("m", "ə m", "am")}

# letter-to-sound for names nothing else covers: (letters, British, American), longest first
_RULES = sorted([
    ("tion", "ʃ ə n", "ʃ ə n"), ("sion", "ʒ ə n", "ʒ ə n"), ("ch", "ʧ", "ʧ"), ("sh", "ʃ", "ʃ"), ("th", "θ", "θ"),
    ("ph", "f", "f"), ("ck", "k", "k"), ("ng", "ŋ", "ŋ"), ("qu", "k w", "k w"), ("wh", "w", "w"), ("kn", "n", "n"),
    ("gh", "", ""), ("ee", "i ː", "i"), ("ea", "i ː", "i"), ("oo", "u ː", "u"), ("ai", "A", "A"), ("ay", "A", "A"),
    ("ei", "A", "A"), ("ey", "A", "A"), ("oa", "Q", "O"), ("ou", "W", "W"), ("ow", "W", "W"), ("oi", "Y", "Y"),
    ("oy", "Y", "Y"), ("au", "ɔ ː", "ɔ"), ("aw", "ɔ ː", "ɔ"), ("ie", "i ː", "i"), ("ia", "i ə", "i ə"),
    ("io", "i Q", "i O"), ("ar", "ɑ ː", "ɑ ɹ"), ("er", "ə", "ɚ"), ("ir", "ɜ ː", "ɜ ɹ"), ("or", "ɔ ː", "ɔ ɹ"),
    ("ur", "ɜ ː", "ɜ ɹ"), ("a", "a", "æ"), ("e", "ɛ", "ɛ"), ("i", "ɪ", "ɪ"), ("o", "ɒ", "ɑ"), ("u", "ʌ", "ʌ"),
    ("y", "ɪ", "ɪ"), ("b", "b", "b"), ("c", "k", "k"), ("d", "d", "d"), ("f", "f", "f"), ("g", "ɡ", "ɡ"),
    ("h", "h", "h"), ("j", "ʤ", "ʤ"), ("k", "k", "k"), ("l", "l", "l"), ("m", "m", "m"), ("n", "n", "n"),
    ("p", "p", "p"), ("q", "k", "k"), ("r", "ɹ", "ɹ"), ("s", "s", "s"), ("t", "t", "t"), ("v", "v", "v"),
    ("w", "w", "w"), ("x", "k s", "k s"), ("z", "z", "z"),
], key=lambda r: -len(r[0]))
_BY_LETTERS = {letters: (gb, us) for letters, gb, us in _RULES}
_LONG = {"a": ("A", "A"), "e": ("i ː", "i"), "i": ("I", "I"), "o": ("Q", "O"), "u": ("j u ː", "j u")}


def _pieces(spec):
    """"jar /v ɪ s/" -> ["jar", "/v ɪ s/"]"""
    return re.findall(r"/[^/]+/|\S+", spec)


def _last_sound(ph):
    for tok in reversed(ph.split()):
        if tok not in MARKS:
            return tok
    return ""


def _demote(ph):
    return ph.replace("ˈ", "ˌ")


def _join(parts, stress_last=False):
    """Phonemes of parts said as one word: one main stress (the first part's, or the last's for acronyms)."""
    if stress_last:
        return " ".join([_demote(p) for p in parts[:-1]] + parts[-1:])
    return " ".join(parts[:1] + [_demote(p) for p in parts[1:]])


class Lexicon:
    def __init__(self, main, extra=None, tokens=None):
        self.tokens = set(tokens) if tokens else None     # the model's phoneme set: anything else is refused
        self.words = {}
        for f in (main, extra):
            if f and Path(f).exists():
                for line in Path(f).read_text(encoding="utf-8").splitlines():
                    w, _, ph = line.strip().partition(" ")
                    if w and ph:
                        self.words.setdefault(w, ph)
        self.extra = Path(extra) if extra else None
        self.gb = "ː" in self.words.get("see", "ː")
        self.loaded = set(self.words)   # what the TTS was built with
        self.pending = {}               # composed since: word -> (phonemes, stand-in)
        self.saved = set()              # pending ones already written to the extra lexicon

    def known(self, w):
        return w in self.words

    # ---------------------------------------------------------------- building a pronunciation
    def compose(self, word, depth=0):
        """(phonemes, stand-in text) for a word the lexicon lacks; phonemes None when nothing fits."""
        w = word.lower().replace("’", "'")
        if w in NAMES:
            return self._parts(_pieces(NAMES[w])), None
        if re.fullmatch(r"[A-Z]{2,6}", word):                              # GPU, KDE
            return self._letters(word), " ".join(word)
        m = re.fullmatch(r"([A-Z]{2,6})['’]?s", word)                      # GPUs, GPU's
        if m:
            base = self._letters(m.group(1))
            return (base + " z" if base else None), " ".join(m.group(1))
        if "-" in w:                                                        # self-hosted
            parts = [p for p in w.split("-") if p]
            got = [self._word(p, depth + 1) for p in parts]
            if got and all(ph for ph, _ in got):
                return _join([ph for ph, _ in got]), " ".join(t or p for (_, t), p in zip(got, parts))
            return None, None
        for suffix, (vowel, consonant, said) in CONTRACTIONS.items():     # that'll, it'd
            b = w[:-len(suffix)]
            if w.endswith(suffix) and self.known(b):
                ph = self.words[b]
                return f"{ph} {vowel if _last_sound(ph) in VOWELS else consonant}", f"{b} {said}"
        got = self._suffixed(w, depth)                                      # apps, what's, rebooting
        if got[0]:
            return got
        parts = self._split(w)                                              # github = git + hub
        if parts:
            return _join([self.words[p] for p in parts]), " ".join(parts)
        if w.isalpha():
            return self._guess(w), None                                     # Vivia, Zinoxx
        return None, None

    def _word(self, w, depth):
        if self.known(w):
            return self.words[w], w
        return self.compose(w, depth) if depth < 3 else (None, None)

    def _letters(self, w):
        parts = [self.words.get(c) for c in w.lower()]
        return _join(parts, stress_last=True) if parts and all(parts) else None

    def _parts(self, parts):
        out = []
        for p in parts:
            if p.startswith("/"):
                out.append(p.strip("/"))
            elif self.known(p):
                out.append(self.words[p])
            else:
                return None
        return _join(out)

    def _suffixed(self, w, depth):
        """Plurals, possessives, -ing and -ed of a word: apps, what's, Vivia's, rebooting, crashed."""
        def sib(ph):
            last = _last_sound(ph)
            return "ɪ z" if last in SIBILANTS else "s" if last in VOICELESS else "z"
        for end in ("'s", "s'", "s"):
            b = w[:-len(end)]
            if not w.endswith(end) or len(b) < 2:
                continue
            if self.known(b):
                ph, said = self.words[b], b
            elif depth == 0 and (end != "s" or b in NAMES or self._split(b)):
                ph, said = self.compose(b, depth + 1)   # (Vivia's, githubs: build the base first)
            else:
                continue
            if ph:
                if end == "'s" and b in ("what", "that", "here", "where", "how", "who"):
                    said = f"{b} is"
                return f"{ph} {sib(ph)}", said
        if w.endswith("ies") and self.known(w[:-3] + "y"):
            b = w[:-3] + "y"
            return f"{self.words[b]} z", b
        if w.endswith("es") and self.known(w[:-2]) and _last_sound(self.words[w[:-2]]) in SIBILANTS:
            return f"{self.words[w[:-2]]} ɪ z", w[:-2]
        if w.endswith("ing"):
            for b in (w[:-3], w[:-3] + "e", w[:-4] if w[-4:-3] == w[-5:-4] else None):
                if b and len(b) > 1 and self.known(b):
                    return f"{self.words[b]} ɪ ŋ", b
        if w.endswith("ed"):
            for b in (w[:-2], w[:-1], w[:-3] if w[-3:-2] == w[-4:-3] else None):
                if b and len(b) > 1 and self.known(b):
                    last = _last_sound(self.words[b])
                    return f"{self.words[b]} {'ɪ d' if last in ('t', 'd') else 't' if last in VOICELESS else 'd'}", b
        return None, None

    def _split(self, w):
        """The fewest known words of three letters or more that spell `w` (two or three of them)."""
        if not w.isalpha() or len(w) < 6:
            return None
        n = len(w)
        best = [None] * (n + 1)                 # best[i]: the fewest pieces spelling w[:i]
        best[0] = []
        for i in range(3, n + 1):
            for j in range(max(0, i - 14), i - 2):
                if best[j] is not None and len(best[j]) < 3 and self.known(w[j:i]) and \
                        (best[i] is None or len(best[j]) + 1 < len(best[i])):
                    best[i] = best[j] + [w[j:i]]
        return best[n] if best[n] and len(best[n]) > 1 else None

    def _guess(self, w):
        """Letter-to-sound for a name: rough, but better than the silence Kokoro gives it."""
        col = 0 if self.gb else 1
        w = re.sub(r"([b-df-hj-np-tv-z])\1", r"\1", w)            # doubled consonants: zinoxx -> zinox
        out, i, stressed = [], 0, False
        while i < len(w):
            m = re.match(r"([aeiou])([b-df-hj-np-tv-z])e$", w[i:])  # a silent final e: kite, Kate
            if m and i > 0:
                ph, i = _LONG[m.group(1)][col] + " " + _BY_LETTERS[m.group(2)][col], len(w)
            elif w[i] == "y" and i == 0:
                ph, i = "j", i + 1
            elif w[i] == "y" and i == len(w) - 1:
                ph, i = "i", i + 1
            elif w[i] == "c" and i + 1 < len(w) and w[i + 1] in "eiy":
                ph, i = "s", i + 1
            else:
                for letters, gb, us in _RULES:
                    if w.startswith(letters, i):
                        ph, i = (gb, us)[col], i + len(letters)
                        break
                else:
                    ph, i = "", i + 1
            if ph and not stressed and ph.split()[0][0] in VOWELS:
                ph, stressed = "ˈ " + ph, True
            if ph:
                out.append(ph)
        return " ".join(out) or None

    # ---------------------------------------------------------------- text for the TTS
    def prepare(self, text):
        """`text` with each word the TTS can't say yet swapped for a stand-in it can (the word itself when
        there's none: it's skipped). New pronunciations wait in `pending` for save()."""
        def fix(m):
            word = m.group()
            w = word.lower().replace("’", "'")
            if w in self.loaded:
                return word.replace("’", "'")
            if w not in self.pending:
                ph, stand_in = self.compose(word)
                if not ph or (self.tokens and not set(ph.split()) <= self.tokens):
                    return word
                self.pending[w] = (ph, stand_in)
            return self.pending[w][1] or word
        return WORD.sub(fix, text)

    def save(self):
        """Append the new pronunciations to the extra lexicon; True when there were any."""
        new = {w: ph for w, (ph, _) in self.pending.items() if w not in self.saved}
        if not new or not self.extra:
            return False
        self.extra.parent.mkdir(parents=True, exist_ok=True)
        with self.extra.open("a", encoding="utf-8") as f:
            for w, ph in sorted(new.items()):
                f.write(f"{w} {ph}\n")
        self.saved.update(new)
        return True

    def reloaded(self):
        """The TTS was rebuilt with the extra lexicon: everything saved is now said natively."""
        for w in self.saved:
            self.words.setdefault(w, self.pending[w][0])
        self.loaded.update(self.saved)

    def write_names(self):
        """Put the names above into the extra lexicon. Call it before building the TTS: they count as loaded."""
        missing = {}
        for w, spec in NAMES.items():
            if w not in self.loaded:
                ph = self._parts(_pieces(spec))
                if ph and (not self.tokens or set(ph.split()) <= self.tokens):
                    missing[w] = ph
        if missing and self.extra:
            self.extra.parent.mkdir(parents=True, exist_ok=True)
            with self.extra.open("a", encoding="utf-8") as f:
                for w, ph in sorted(missing.items()):
                    f.write(f"{w} {ph}\n")
            self.words.update(missing)
            self.loaded.update(missing)
        return missing
