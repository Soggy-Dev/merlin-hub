"""Asks the running briefing questions aloud, the way the hall does, and shows who answered and how long it took. The questions are read out by a voice and heard by his ears first.
What he says from the owner's own data is not printed, only that it came from there.
An answer from outside is kept in local/test-answers.json and played again the next time, at the speed it had. New ones take at most half of the owner's allowance ([tests] in config/merlin.toml).

  python tools/twenty_questions.py general|own|unclear|<a question> ...
"""
import array
import io
import re
import sys
import time
import wave

from voice_times import ROOT, TAIL, ask  # noqa: F401

BASE, SLOW, SOUND = "http://127.0.0.1:8787", 0.8, 1.7  # after this long without an answer, or without its sound, the hall lets him say "One moment, Sir"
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


def length(sound):
    with wave.open(io.BytesIO(sound)) as w:
        return w.getnframes() / w.getframerate()


def one(text, hide):
    """Works out when each thing would be heard in the hall (Mic.tsx): "One moment, Sir" after 0.8 s without an answer, and the answer when its sound is there and that line is over."""
    said, hear = heard(text)
    moment = length(ask(BASE, "/private/say", {"text": "", "who": "merlin", "line": "thinking"}))
    t, line, start, over, whole = time.perf_counter(), None, None, 0.0, []
    now = lambda: time.perf_counter() - t  # noqa: E731
    a = ask(BASE, "/private/talk", {"text": said, "screen": {}, "test": True})
    if now() > SLOW:
        line = SLOW
    while True:
        if a["later"] and not a.get("goes_on"):  # only "one moment": the rest is fetched while he says it
            line = line or now() + 0.05
        elif a["said"]:
            sound = length(ask(BASE, "/private/say", {"text": a["parts"][0], "who": a["who"]}))
            if start is None:
                if line is None and not a.get("goes_on") and now() > SOUND:
                    line = SOUND
                start = max(now(), line + moment if line else 0)
                over = start + sound
            else:
                gap = max(0.0, now() - over)
                whole.append(f"[{gap:.1f} s] " if gap > 0.3 else "")
            whole.append(a["said"] + " ")
        if not a["later"]:
            break
        a = ask(BASE, "/private/talk", {"later": a["later"], "screen": {}})
    first = hear + min(x for x in (line, start) if x is not None)
    told = "".join(whole)
    print(f"\n{said}\n  {a['by'] or 'no model outside, own data or a fixed line'} | first sound {first:.2f} s | ANSWER {hear + (start or 0):.1f} s{' (after one moment)' if line else ''} | pages {[s['from'] for s in a['sources'] if s['url'] and a['by']]}")
    print("  " + (re.sub(r"\d", "#", told)[:60] + "…" if hide and not a["by"] else told), flush=True)
    return hear + (start or 0)


def main():
    for given in sys.argv[1:] or list(ASKED):
        for q in ASKED.get(given, [given]):
            one(q, given == "own" or given not in ASKED or given == "unclear")


if __name__ == "__main__":
    main()
