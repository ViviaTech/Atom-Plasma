"""After a wake: does what it heard sound like something said TO the assistant? (stdlib only, so tests run anywhere.)
The wake is cheap and sometimes wrong: a near-homophone in a conversation, the TV, a name the recognizer wrote
down mangled. The spotter fires, the STT writes whatever followed, and this decides whether it's worth waking the
brain. Unsure means silence: a missed call costs one repeat, an answer to somebody else's talk costs trust.

    garbage        no words, only fillers, noise, a script it doesn't speak ("Όριο τρίγ")      -> ignored
    someone else   "Hey Marco, can you pass the salt"                                          -> ignored
    its name       said first in the transcript, however the recognizer spelled it            -> answered
    a request      a question, a command or a wish, in English, Spanish or Portuguese       -> answered
    anything else  a story, a remark, a long stretch of talk                                    -> ignored

Once a conversation is going (a follow-up, the hotkey) only the first two rules apply: they meant it. The same for
the trained "hey Jarvis" model, which rarely fires on anything else."""
import difflib
import re
import unicodedata
from collections import namedtuple

from . import text

Verdict = namedtuple("Verdict", "answer why")

LEAD = 3                    # (words before its name that still count as calling it: "Okay, hey, Neutrino")

_FILLERS = set("uh um umm uhm er erm ah aha eh ehm oh hm hmm mm mmm mhm huh ha ay ai ui pff tsk".split())
_HAILS = set("hey hi hello yo oye oiga hola ola ei ey oi".split())     # (a greeting: "Hey Marco" is for Marco)
_CROWD = set("guys everyone everybody folks chicos chicas todos gente pessoal malta".split())

# How a request opens, accents dropped: a question word or "can you" (English, Spanish, Portuguese), or a verb in
# its command form. Examples of the shape, not every verb there is.
_ASK = set("what whats when where who whom whose which why how is are do does did can could would will should "
           "que cual cuales quien como cuando donde cuanto puedes podrias puede podes pode podias consegues "
           "quanto qual quais quem onde quando".split())
_DO = set("open close play pause stop resume mute unmute turn switch set show tell find search look check run start "
          "launch restart kill make create write read remind add remove delete send call take give bring lower raise "
          "increase decrease lock activate deactivate enable disable ask say explain list translate calculate count "
          "put move press click scroll minimize maximize fullscreen focus go wait hold undo fix help install update "
          "dim brighten darken skip next previous cancel "
          "abre abrir abra cierra cerrar pon poner reproduce pausa para parar deten silencia quita sube baja busca "
          "buscar muestra muestrame dime dame enciende apaga activa desactiva ejecuta inicia reinicia lanza haz "
          "crea escribe lee recuerdame anade borra envia llama cambia explica traduce calcula mueve mover pulsa "
          "presiona clica minimiza maximiza enfoca espera ayuda arregla instala actualiza oscurece aclara cancela "
          "fecha fechar poe toca reproduz tira baixa procura pesquisa mostra diz liga desliga ativa "
          "desativa executa lanca faz cria escreve lembra adiciona envia muda traduz move mover carrega clica "
          "minimiza maximiza espera ajuda corrige instala atualiza escurece clareia cancela aumenta diminui volta".split())
_SOFT = set("please por favor porfa so and then now ok okay well entonces pues ahora vale bueno entao agora "
            "pronto".split()) | text._GREETING | _FILLERS                        # (skipped before the opening word)
_CALL = (_SOFT - {"o", "ao"}) | {"yeah", "yep", "wait"}  # ("a" = STT for "hey"; "o"/"el"/"the" stay noun articles)
_WISH = re.compile(r"^(i (need|want|would like|d like)|id like|quiero|necesito|quisiera|me gustaria|preciso|quero|"
                   r"gostava|gostaria)\b")


def _words(s):
    return re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", s)


def _garbage(heard):
    """Why `heard` can't be speech meant for it (None when it can be)."""
    words = _words(heard)
    if not words:
        return "no words"
    letters = [c for c in heard if c.isalpha()]
    if letters and sum("LATIN" in unicodedata.name(c, "") for c in letters) < 0.7 * len(letters):
        return "not a language it speaks"                  # (the STT wrote Greek or Chinese for Portuguese)
    low = [text._bare(w) for w in words]
    if all(w in _FILLERS for w in low):
        return "only fillers"
    if len(low) >= 3 and len(set(low)) == 1:
        return "the same word over and over"
    if not any(w.isdigit() or re.search(r"[aeiouy]", w) for w in low):
        return "no real word"
    return None


def _someone_else(heard, name):
    """Who a greeting at the start of `heard` is for ("Hey Marco, ..."), when that isn't the assistant."""
    words = heard.split()
    if len(words) < 2 or text._bare(words[0]) not in _HAILS:
        return None
    who = words[1].strip(",.!?¿¡")
    if text._bare(who) in _CROWD:
        return who
    if not who[:1].isupper():                              # ("Hey, can you ..." has nobody in it)
        return None
    if text.name_span(" ".join(words[1:3]), name) or \
            difflib.SequenceMatcher(None, text._bare(who), text._bare(name)).ratio() >= 0.5:
        return None                                        # (its own name, however the STT bent it)
    return who


def _cue(heard):
    """What makes `heard` look like a request, or None: a question mark, a question word, a command verb, a wish."""
    if "?" in heard or "¿" in heard:
        return "a question"
    raw = heard.split()
    words = [text._bare(x.split("-")[0]) for x in raw]                          # ("mostra-me" = mostra)
    i = 0
    while i < len(words) and (not words[i] or words[i] in _SOFT):
        i += 1                                             # ("Hey, please open ..." / "ok, so ...")
    starts = [i]
    if i + 1 < len(words) and raw[i].endswith(","):
        starts.append(i + 1)                               # (what's left of a name the STT bent: "Jerry, can you ...")
    for s in starts:
        rest = words[s:]
        if _WISH.match(" ".join(rest[:4])):
            return "a wish"
        if rest and (rest[0] in _ASK or rest[0] in _DO):
            return "a question or command"
    return None


def _called(words, span):
    """True when the name at `span` in `words` is a call: nothing before it but a greeting or filler."""
    lead = [text._bare(w) for w in words[:span[0]]]
    return span[0] <= LEAD and all(not w or w in _CALL for w in lead)


def judge(transcript, heard, name, by_name=True):
    """Should `heard` (the request, the wake phrase already cut from it) be answered? `transcript` = everything the
    STT wrote (the name included). by_name = the keyword spotter woke it (not the hotkey, the trained model or a conversation going).
    -> Verdict(answer, why): `why` is a few words for the log."""
    heard = (heard or "").strip()
    why = _garbage(heard)
    if why:
        return Verdict(False, f"garbage: {why}")
    who = _someone_else(heard, name)
    if who:
        return Verdict(False, f"said to {who}")
    if not by_name:
        return Verdict(True, "a conversation was going")
    words = (transcript or "").split()
    span = text.name_span(transcript or "", name)
    if span and _called(words, span):
        return Verdict(True, "it was called by name")
    cue = _cue(heard)
    if cue:
        return Verdict(True, cue)
    return Verdict(False, "its name was only mentioned" if span else "nothing in it asks for anything")
