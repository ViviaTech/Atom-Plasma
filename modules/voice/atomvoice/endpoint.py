"""When has the user finished asking? (stdlib only, so tests run anywhere; the agent feeds it the voice detector's
speech probability every 80 ms frame and Smart Turn's verdict when asked.)

A pause alone doesn't end a request: people stop to think mid-sentence. The turn ends by one of three rules,
whichever comes first, on the latest Smart Turn score (it's scored again as the pause grows):

    finished    Smart Turn is sure the thought is complete, and the pause has lasted a little while
    unsure      it can't tell: wait longer
    unfinished  it says the thought isn't over, or the words end on "the", "and", "um"...: wait longest

Smart Turn hears only the voice's melody, so a request that trails off on "open the" can sound finished. The
words settle that: when a finished or unsure turn would end, the agent finishes the transcript (a streaming one
holds its last word back until then) and hands it to `words()`; a dangling last word turns it into unfinished.

The waits come from the `pause` setting (snappy | normal | patient). The voice detector has hysteresis: it takes
a clear word to count as talking, but once talking only a real drop counts as silence, and a word resumed softly
(two frames in a row above the lower line) resets the pause.
"""
import re

F = 0.08                        # seconds per frame
VAD_ON = 0.5                    # a frame this sure is speech
VAD_OFF = 0.35                  # talking goes on until a frame falls below this
FIRST_SCORE_S = 0.24            # the first Smart Turn verdict, this far into a pause
RESCORE_S = 0.4                 # then again every so often while the pause grows
UNSURE_SCORE = 0.15             # below this, Smart Turn says "not finished"

PAUSES = {
    #          a "finished" turn ends after   (if Smart Turn scores at least)   unsure   unfinished   grace
    "snappy":  {"finish": 0.3, "finish_score": 0.5, "unsure": 1.0, "unfinished": 1.8, "grace": 0.6},
    "normal":  {"finish": 0.45, "finish_score": 0.5, "unsure": 1.5, "unfinished": 2.4, "grace": 1.0},
    "patient": {"finish": 0.6, "finish_score": 0.6, "unsure": 2.0, "unfinished": 3.0, "grace": 1.5},
}
DEFAULT = "patient"

# Words a request doesn't end on (English, Portuguese, Spanish). Only clear cases: words that also close a real
# sentence ("on", "for", "do", "no", "que" in "por qué") are left out, so a finished request never waits for them.
DANGLING = frozenset("""
    the a an and or but to of my your our their its because um uh er erm hmm
    o os as uma e ou mas de da dos das para pra com porque meu minha seu sua
    el la los las y pero del en con mi
""".split())


def preset(name):
    return PAUSES.get(str(name or "").lower()) or PAUSES[DEFAULT]


def sounds_unfinished(text):
    """True when the words so far stop on a word no request ends on ("open the", "and um")."""
    words = re.findall(r"[^\W\d_]+", (text or "").lower())
    return bool(words) and words[-1] in DANGLING


class Endpoint:
    """One utterance, from its first word: feed `voice(p)` per frame; when `wants_score()`, give `scored()` Smart
    Turn's probability; `done()` says which rule ended the turn (None = keep listening)."""

    def __init__(self, pause=DEFAULT):
        self.name = pause if pause in PAUSES else DEFAULT
        self.p = PAUSES[self.name]
        self.speaking = True
        self.soft = 0                   # quiet-but-voiced frames in a row during a pause
        self.silent = 0                 # frames since the last voiced one
        self.next_score = FIRST_SCORE_S
        self.score = None               # the latest Smart Turn verdict in this pause (None: not scored yet)
        self.dangling = False           # the words so far end on "the", "and"...
        self.worded = False             # words() was told the transcript in this pause
        self.scores = []                # every verdict this utterance (for the log)
        self.resumes = 0                # pauses long enough to score that the user then talked through

    @property
    def pause(self):
        return self.silent * F

    def voice(self, p):
        """One frame's speech probability; True while the user is talking."""
        if self.speaking:
            if p >= VAD_OFF:
                self.silent = 0
                return True
            self.speaking = False
        else:
            self.soft = self.soft + 1 if p >= VAD_OFF else 0
            if p >= VAD_ON or self.soft >= 2:
                if self.score is not None:
                    self.resumes += 1
                self.speaking = True
                self.soft = 0
                self.silent = 0
                self.next_score = FIRST_SCORE_S
                self.score = None
                self.dangling = False
                self.worded = False
                return True
        self.silent += 1
        return False

    def wants_score(self):
        return not self.speaking and self.pause >= self.next_score - 1e-9

    def scored(self, prob):
        self.score = float(prob)
        self.scores.append(round(self.score, 2))
        self.next_score = self.pause + RESCORE_S

    def needs_words(self, rule):
        """True when a turn about to end by `rule` should first be checked for a dangling last word."""
        return rule in ("finished", "unsure") and not self.worded

    def words(self, text):
        """The transcript of this utterance up to the pause; True when it ends on a dangling word."""
        self.worded = True
        self.dangling = sounds_unfinished(text)
        return self.dangling

    def kind(self):
        """What the latest verdict says: finished | unsure | unfinished (None before the first one)."""
        if self.score is None:
            return None
        if self.dangling or self.score < UNSURE_SCORE:
            return "unfinished"
        return "finished" if self.score >= self.p["finish_score"] else "unsure"

    def done(self):
        """None while the turn goes on, else the rule that ends it (finished | unsure | unfinished)."""
        k = None if self.speaking else self.kind()
        if k is None:
            return None
        pause = self.pause + 1e-9
        if k == "finished":
            if pause >= self.p["finish"]:
                return "finished"
            return None
        return k if pause >= self.p[k] else None
