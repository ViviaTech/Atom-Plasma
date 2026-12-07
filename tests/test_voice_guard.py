"""modules/voice: the false-wake guard (atomvoice/guard.py, stdlib only). After a wake, what it heard must sound like
a request for it, else it stays silent: garbage, talk to somebody else, a story. Cases marked (journal) are real
transcripts from this machine's voice log."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "modules/voice"))

from atomvoice import guard  # noqa: E402


def verdict(transcript, heard, name="Neutrino", by_name=True):
    return guard.judge(transcript, heard, name, by_name)


class Garbage(unittest.TestCase):
    def test_noise_is_ignored_even_in_a_conversation(self):
        for heard in ("Όριο τρίγ",                          # (journal: a Portuguese attempt the STT wrote in Greek)
                      "你好吗", "хм да", "О три но",       # (Cyrillic for "Olá Neutrino": same failure as the Greek)
                       "Mm.", "Uh, um...", "hmm hmm", "la la la la", "...", "!?", "pfft", "tsk tsk",
                      "", "  "):
            for by_name in (True, False):
                v = verdict(f"Neutrino {heard}", heard, by_name=by_name)
                self.assertFalse(v.answer, (heard, by_name, v))
                self.assertTrue(v.why.startswith("garbage"), (heard, v))

    def test_short_real_replies_are_not_garbage(self):
        for reply in ("Opus.", "Yes", "five", "5", "Sonnet", "No, wait", "no no no stop", "Sim", "sí", "Ana"):
            self.assertTrue(verdict("", reply, by_name=False).answer, reply)


class SomeoneElse(unittest.TestCase):
    def test_a_greeting_for_another_name_is_ignored(self):
        for heard, who in (("Hey Marco, can you pass me the charger?", "Marco"),
                           ("Oye Ana, ¿puedes pasarme el cargador?", "Ana"),
                           ("Olá João, podes passar-me o carregador?", "João"),
                           ("Hey Siri, what's the weather", "Siri"),
                           ("hey guys open the door", "guys"),
                           ("Hola chicos, ¿qué tal?", "chicos")):
            for by_name in (True, False):
                v = verdict(f"No, Dino, {heard}", heard, by_name=by_name)
                self.assertEqual((v.answer, v.why), (False, f"said to {who}"), (heard, by_name))

    def test_a_greeting_without_a_name_in_it_is_not_for_someone(self):
        for heard in ("Hey, can you open YouTube", "Hola, ¿qué hora es?", "Hey there, play some music"):
            self.assertTrue(verdict(f"Neutrino {heard}", heard).answer, heard)

    def test_its_own_name_bent_by_the_recognizer_is_not_someone(self):
        for heard in ("Hey Nutrino, what time is it", "Hola Neutrina, ¿qué hora es?"):
            self.assertTrue(verdict(heard, heard).answer, heard)


class Called(unittest.TestCase):
    """The name first in the transcript is the call itself, whatever follows (journal: all of these were answered)."""

    def test_by_name(self):
        for full, heard in (("Hey Neutrino, can you open up the top, please", "can you open up the top, please"),
                            ("Neutrino, puedes abrir YouTube", "puedes abrir YouTube"),
                            ("Neutrino seems to not be working", "seems to not be working"),
                            ("Neutrino Make Claude do the Never mind", "Make Claude do the Never mind"),
                            ("Han o trino, can you please ano YouTube", "can you please ano YouTube"),
                            ("Hey New Trino", "the weather"),
                            ("Oye Neutrino, hoy hace frío", "hoy hace frío"),
                            ("Okay, hey, Neutrino, I had a thought", "I had a thought")):
            v = verdict(full, heard)
            self.assertEqual((v.answer, v.why), (True, "it was called by name"), (full, v))

    def test_a_long_request_is_fine(self):
        heard = ("por favor, puedes spawnear un agente de Opus en extra alto para verificar la manera en que tú "
                 "obtienes las palabras en español y en portugués porque ahora mismo solo funciona cuando lo digo "
                 "perfectamente y quiero que sea un poco más flexible con mi pronunciación")
        self.assertGreater(len(heard.split()), 30)
        for full in ("Neutrino, " + heard, heard):                 # (named, or the STT lost the name: it opens with a request)
            self.assertTrue(verdict(full, heard).answer)


class Requests(unittest.TestCase):
    """The spotter fired on something that wasn't clearly the name: what follows has to ask for something."""

    def test_questions_and_commands_in_three_languages(self):
        for heard in ("what time is it", "What's the GPU temperature", "turn on the keyboard lights, please",
                      "Can you mute the TV", "please open the browser", "Hey, play some music", "ok so restart the shell",
                      "I need a timer for ten minutes", "show me the weather", "is it going to rain",
                      "qué hora es", "pon música", "¿Puedes abrir YouTube", "enciende las luces del teclado",
                      "quiero saber el tiempo de mañana", "dime qué hora es",
                      "que horas são", "abre o navegador", "podes ligar as luzes?", "preciso de um temporizador",
                      "desliga a música", "Mostra-me o tempo"):
            v = verdict(f"Dino {heard}", heard)
            self.assertTrue(v.answer, (heard, v))

    def test_talk_that_asks_for_nothing_is_ignored(self):
        for heard in ("I don't think so", "and then she said she would come tomorrow", "that's what he told me",
                      "yeah I know, it was a long day", "seems to not be working",
                      "entonces le dije que no podía venir mañana", "no, yo creo que no",
                      "então eu disse-lhe que não podia ir amanhã", "pois, foi um dia longo",
                      "the detector at CERN is huge", "please"):
            v = verdict(f"No, Dino, {heard}", heard)
            self.assertFalse(v.answer, (heard, v))
            self.assertIn("asks for anything", v.why)

    def test_the_name_as_a_noun_is_not_a_call(self):
        """(synthesized speech through the real spotter and STT: all three woke it, none was for it)"""
        for full, heard in (("El neutrino es una partícula muy pequeña que casi no pesa nada",
                             "es una partícula muy pequeña que casi no pesa nada"),
                            ("O neutrino é uma partícula muito pequena e quase não tem massa",
                             "é uma partícula muito pequena e quase não tem massa"),
                            ("The neutrino has almost no mass", "has almost no mass"),
                            ("Un neutrino atraviesa la Tierra", "atraviesa la Tierra")):
            v = verdict(full, heard)
            self.assertEqual((v.answer, v.why), (False, "its name was only mentioned"), full)

    def test_the_recognizers_hey_is_still_a_call(self):
        """(real STT output: "Hey Neutrino, open YouTube" came back as "A neutrino open YouTube")"""
        self.assertTrue(verdict("A neutrino open YouTube", "open YouTube").answer)
        self.assertTrue(verdict("Okay hey Neutrino I had a thought", "I had a thought").answer)
        # (a correction prefixed by "Yeah, a nutrito" must not be dropped)
        self.assertTrue(verdict(
            "Yeah, a nutrito no no don't close end browser close focus TV mode and puts end browser on my left monitor",
            "no no don't close end browser close focus TV mode and puts end browser on my left monitor",
        ).answer)
        # Everyday desktop action verbs ("put", "move", "press", "click", "fullscreen") count as commands
        for heard in ("put Zen browser on my left monitor", "move this window to the TV",
                      "press play", "fullscreen that video", "mueve el navegador a la tele"):
            self.assertTrue(verdict(f"Dino {heard}", heard).answer, heard)

    def test_a_mention_inside_a_sentence_is_not_a_call(self):
        full = "I was reading about the neutrino detector at CERN"
        v = verdict(full, "detector at CERN")
        self.assertEqual((v.answer, v.why), (False, "its name was only mentioned"))
        self.assertTrue(verdict("what is a neutrino", "what is a neutrino").answer)       # (but a question is a request)

    def test_what_is_left_of_a_bent_name_does_not_hide_the_request(self):
        """(journal: Jarvis came out as Jerry, J, He... and the request after it was real)"""
        for full, heard in (("Hey Jerry, can you hear me right now", "Jerry, can you hear me right now"),
                            ("Hey J, can you say something", "J, can you say something"),
                            ("Hey Jerry, can you activate TV focused mode, please",
                             "Jerry, can you activate TV focused mode, please"),
                            ("He activate", "He activate"), ("Eh pon música", "Eh pon música")):
            v = guard.judge(full, heard, "Jarvis", True)
            self.assertTrue(v.answer, (full, v))
        v = verdict("Marco, I don't think so", "Marco, I don't think so")        # (a name and a remark: still nothing)
        self.assertFalse(v.answer)

    def test_conversation_already_going_trusts_the_user(self):
        for heard in ("The second one", "that sounds good", "sí, gracias", "pois"):
            self.assertTrue(verdict("", heard, by_name=False).answer, heard)

    def test_the_hotkey_never_needs_the_name(self):
        self.assertTrue(verdict("", "I don't think so", by_name=False).answer)


class Wording(unittest.TestCase):
    def test_every_verdict_explains_itself(self):
        for args in (("", "", "Neutrino", True), ("x", "Hey Marco, hi", "Neutrino", True),
                     ("Neutrino hi", "what", "Neutrino", True), ("", "pois", "Neutrino", True)):
            v = guard.judge(*args)
            self.assertIsInstance(v.answer, bool)
            self.assertTrue(v.why and v.why == v.why.strip())


if __name__ == "__main__":
    unittest.main()
