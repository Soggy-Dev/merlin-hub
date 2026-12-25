"""Keeps Merlin ready: his ears, his voice and the language model are loaded and tried once when M.E.R.L.I.N. starts, and stay loaded.

The graphics card is given back for a solver, a game and the owner's own switch, and the model's memory when little is left. Afterwards it is loaded again by itself.
"""
import threading
import time
from typing import Any, Callable, Dict

from . import brain as brains
from . import machine
from .sources.inside import memory

LOOK = 5  # seconds between two looks
RENEW = 600  # Ollama lets a model go after brains.STAY without use, so it is told again well before that
SHORT = 1.2  # GB of free memory below which the model leaves
SPARE = 1.5  # GB that must be free beyond what the model needs, before it comes back after that
MODEL, BOTH = 5.0, 6.6  # GB of the graphics card: what the language model needs, and what must be free for the large ears to be loaded before it
AGAIN = 20  # seconds until the large ears are tried again when there was no room for them
REST = 600  # seconds it then stays away at least, so that it doesn't come and go


def card() -> str:
    """Why the graphics card isn't free: a game, a solver, or the owner's switch."""
    from router import gpu

    return gpu.taken()


class Warm(threading.Thread):
    def __init__(self, cfg: Dict[str, Any], brain, ears=None, lines: Callable[[], None] = lambda: None, clock=time.monotonic):
        super().__init__(daemon=True)
        self.cfg, self.brain, self.ears, self.lines, self.clock = cfg, brain, ears, lines, clock
        self.speech, self.model, self.why, self.short, self.renewed, self.away, self.tried = False, False, "", 0, 0.0, 0.0, 0.0

    def state(self) -> Dict[str, Any]:
        """For the hall and the launcher. `ready`: nothing has to be loaded any more before he answers, or it is left out on purpose and `why` says so."""
        return {"ready": self.speech and (self.model or bool(self.why)), "model": self.model, "why": self.why}

    def run(self) -> None:
        threading.Thread(target=self.speak, daemon=True).start()
        while True:
            try:
                self.look()
            except Exception as e:  # he answers without it, only later
                print(f"[briefing] warm: {type(e).__name__}", flush=True)
            time.sleep(LOOK)

    def speak(self) -> None:
        """The ears and the voice, each tried once: the first time takes longer than all the others."""
        for part in (self.ears_first, lambda: self.ears and self.ears.here and self.ears.hear(bytes(32000)), self.lines):
            try:
                part()
            except Exception as e:
                print(f"[briefing] warm: {type(e).__name__}", flush=True)
        self.speech = True

    def ears_first(self) -> None:
        """At the start the large speech model is loaded before anything else if the card has room for both: it takes a few seconds, the language model up to twenty, and until then the smaller ears would listen, which make more mistakes."""
        if self.ears and self.ears.here and isinstance(self.brain, brains.Gemma) and not card():
            free = machine.graphics_free()
            if brains.loaded(self.cfg) or free is not None and free >= BOTH:
                self.ears.lift(free)

    def ears_up(self) -> None:
        """The large speech model goes on the graphics card once the language model is there and enough is left."""
        if self.ears and self.speech and not getattr(self.ears, "card", None) and self.clock() >= self.tried:
            self.tried = self.clock() + AGAIN
            try:
                self.ears.lift(machine.graphics_free())
            except Exception as e:  # then the other one goes on listening
                self.tried = self.clock() + 6 * AGAIN
                print(f"[briefing] ears on the card: {type(e).__name__}", flush=True)

    def ears_down(self) -> None:
        if self.ears and getattr(self.ears, "card", None):
            self.ears.drop()

    def look(self) -> None:
        if not isinstance(self.brain, brains.Gemma):
            self.why = "the model isn’t on this computer"
            return
        there, why = brains.loaded(self.cfg), card()
        if why:
            self.ears_down()
            if there:
                brains.unload(self.cfg)
            self.model, self.why, self.short = False, why, 0
            return
        self.short = self.short + 1 if memory()["free"] < SHORT else 0
        if self.short >= 2 and there:
            brains.unload(self.cfg)
            there = ""
        if self.model and not there:  # sent away because memory is short, here or by the hub
            self.model, self.away, self.why = False, self.clock(), "memory is short"
        if there:
            if not self.model or self.clock() - self.renewed > RENEW:
                brains.hold(self.cfg, there)
                self.renewed = self.clock()
            self.model, self.why = True, ""
            self.ears_up()
            return
        if self.away and (self.clock() - self.away < REST or memory()["free"] < self.brain.cfg["free_gb"] + SPARE):
            return
        self.away = 0.0
        if (machine.graphics_free() or 0) < MODEL:
            self.ears_down()  # the language model needs more room, so it goes first
        g = brains.smart(self.cfg, self.brain)
        try:
            g.ask("You are a butler.", "Say: ready.", 4, stay=brains.STAY)
            self.model, self.why, self.renewed = True, "", self.clock()
        except brains.Unavailable as e:
            self.model, self.why = False, str(e)
