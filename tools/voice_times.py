"""How long it takes from the owner's last word to Merlin's first sound, step by step, with the recordings from "Read ten sentences".
It asks the running briefing the way the hall does. Prints times and kinds of answers, never what was answered: that can hold money.

  python tools/voice_times.py [rounds] [address]
"""
import io
import json
import sys
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIPS = ROOT / "local" / "briefing" / "ears-test"
RATE, TAIL = 16_000, 0.26  # the hall listens on this long after the button is let go
SAFE = {9: "Open the vault."}  # number ten saves an article, so only its hearing is timed as it was read out


def ask(base, path, body=None, sound=False):
    data = body if sound else None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(base + path, data, {"Origin": "http://localhost:3100", "Content-Type": "application/octet-stream" if sound else "application/json"})
    with urllib.request.urlopen(r, timeout=200) as a:
        got = a.read()
    return got if a.headers["Content-Type"].startswith("audio") else json.loads(got)


def words_end(sound):
    """Seconds at which the last word ends, so that silence at the end of a recording isn't counted as speech."""
    import array
    a = array.array("h", sound)
    n = RATE // 50
    loud = [i for i in range(0, len(a) - n, n) if sum(x * x for x in a[i:i + n]) / n > 250 ** 2]
    return (loud[-1] + n) / RATE if loud else len(a) / RATE


def first_sound(base, a):
    """What the hall does until it can play the first piece. An older briefing doesn't send the pieces along."""
    parts = a.get("parts") or ask(base, "/private/words", {"text": a["said"]})["parts"]
    ask(base, "/private/say", {"text": parts[0], "who": a["who"]})


def one(base, n, sound):
    out, t0 = {"n": n + 1}, time.perf_counter()
    heard = ask(base, "/hear", sound, True)
    t1 = time.perf_counter()
    out["hear"] = TAIL + t1 - t0
    a = ask(base, "/private/talk", {"text": SAFE.get(n) or heard["ask"] or heard["text"], "screen": {}})
    t2 = time.perf_counter()
    out["think"], line = t2 - t1, None
    if a["later"]:  # a line that bridges the wait is said first
        first_sound(base, a)
        t3 = time.perf_counter()
        line, out["line"] = True, t3 - t0 + TAIL
        a = ask(base, "/private/talk", {"later": a["later"], "screen": {}})
        out["think"] = time.perf_counter() - t1
        t2 = time.perf_counter()
    if a["said"]:
        first_sound(base, a)
    out["voice"] = time.perf_counter() - t2
    out["answer"] = TAIL + time.perf_counter() - t0
    out["first"] = out["line"] if line else out["answer"]
    out["letters"] = len(a["said"])
    return out


def main():
    rounds, base = int(sys.argv[1]) if len(sys.argv) > 1 else 1, sys.argv[2] if len(sys.argv) > 2 else "http://127.0.0.1:8787"
    clips = []
    for n in range(10):
        with wave.open(str(CLIPS / f"clip-{n + 1:02}.wav")) as w:
            clips.append(w.readframes(w.getnframes()))
    for r in range(rounds):
        print(f"round {r + 1}   seconds from the last word:  heard  thought  voice made | first sound  first of the answer")
        rows = []
        for n, sound in enumerate(clips):
            sound = sound[:int(min(len(sound) / 2, (words_end(sound) + TAIL) * RATE)) * 2]
            rows.append(x := one(base, n, sound))
            print(f"  {x['n']:2}  {x['hear']:5.2f}  {x['think']:6.2f}  {x['voice']:6.2f} | {x['first']:6.2f}  {x['answer']:6.2f}   {x['letters']} letters", flush=True)
        for k in ("hear", "think", "voice", "first", "answer"):
            v = sorted(x[k] for x in rows)
            print(f"  {k:7} middle {(v[4] + v[5]) / 2:5.2f}   slowest {v[-1]:5.2f}")


if __name__ == "__main__":
    main()
