"""Asks the running briefing questions aloud, the way the hall does, and shows who answered and how long it took. The questions are read out by a voice and heard by his ears first.
What he says from the owner's own data is not printed, only that it came from there.

  python tools/twenty_questions.py general|own|unclear|<a question> ...
"""
import array
import io
import re
import sys
import time
import wave

from voice_times import ROOT, TAIL, ask  # noqa: F401

BASE, SLOW, SOUND = "http://127.0.0.1:8787", 0.8, 1.05  # after this long without an answer, or without its sound, the hall lets him say "One moment, Sir"
ASKED = {
    "general": ["Explain Iron Man, the first movie.", "Who plays him?", "Go deeper.", "Why is the sky blue?", "How does a jet engine work?", "When did the Berlin Wall fall?", "I can't sleep. Any advice?", "Tell me a joke.", "Who won the last Formula One race?", "What is the capital of Australia?"],
    "own": ["What needs me?", "How did my stocks do today?", "What's next on my calendar?", "How's the weather tomorrow?", "Did I spend more this month than last month?"],
    "unclear": ["How do bills become laws?", "What is the neutral point of an aircraft?", "What happened in the stock market crash of nineteen twenty-nine?", "What's a good name for a cat?", "What did Claude find last?"],
}


def heard(text):
    """The question as his ears hear it, from the banker's voice, so that it isn't taken for Merlin's own."""
    with wave.open(io.BytesIO(ask(BASE, "/private/say", {"text": text, "who": "banker"}))) as w:
        rate, a = w.getframerate(), array.array("h", w.readframes(w.getnframes()))
    n = int(len(a) * 16_000 / rate)
    sound = array.array("h", (a[int(i * rate / 16_000)] for i in range(n))).tobytes()
    t = time.perf_counter()
    got = ask(BASE, "/hear", sound, True)
    return got["ask"] or got["text"], TAIL + time.perf_counter() - t


def one(text, hide):
    said, hear = heard(text)
    t, first, moment = time.perf_counter(), None, False
    a = ask(BASE, "/private/talk", {"text": said, "screen": {}})
    took = time.perf_counter() - t
    if took > SLOW:
        first, moment = hear + SLOW, True
    while True:
        if a["said"]:
            ask(BASE, "/private/say", {"text": (a.get("parts") or [a["said"]])[0], "who": a["who"]})
            sound = time.perf_counter() - t
            if first is None:
                first, moment = hear + (sound if a["later"] else min(sound, SOUND)), bool(a["later"]) or sound > SOUND
        if not a["later"]:
            break
        a = ask(BASE, "/private/talk", {"later": a["later"], "screen": {}})
    whole = hear + time.perf_counter() - t
    print(f"\n{said}\n  {a['by'] or 'no model outside, own data or a fixed line'} | first sound {first:.2f} s{' (one moment)' if moment else ''} | answer {whole:.1f} s | pages {[s['from'] for s in a['sources'] if s['url'] and a['by']]}")
    print("  " + (re.sub(r"\d", "#", a["said"])[:60] + "…" if hide and not a["by"] else a["said"]), flush=True)


def main():
    for given in sys.argv[1:] or list(ASKED):
        for q in ASKED.get(given, [given]):
            one(q, given == "own" or given not in ASKED or given == "unclear")


if __name__ == "__main__":
    main()
