"""Asks for a topic and then "Go deeper" three times, with the code as it is on the disk, and shows what he says, when his first sentence is there and what was dropped as a repeat.

  python tools/go_deeper.py [--second] [world] [entry "words of an entry's title"] ["a question / its follow-up" ...]   (with local/briefenv)

It starts a router of its own (port 8791) and has a briefing of its own with an empty vault, so the running ones aren't touched. General answers are marked as tests: kept in local/test-answers.json,
played again the next time, and never asked of Grok. The hub's entries are only read, and only the model on this computer sees them.
--second: the second fast model is asked first, for when the first one has used its half of the day.
"""
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
from briefing import brain, config, further, general, talk  # noqa: E402
from briefing.net import Reader  # noqa: E402
from briefing.private import Private  # noqa: E402
from briefing.sources import inside  # noqa: E402
from briefing.store import Hidden  # noqa: E402

PORT = 8791
WORLD = [["Explain Iron Man, the first movie.", "Who plays him?"], ["How does a jet engine work?"], ["When did the Berlin Wall fall?"]]
ROUTER = f"from router import config, service; c = config.load(); c['quick']['models'] = c['quick']['models'][::{{}}]; service.server(service.Service(c), config.secret(c['service']['secret_env']), {PORT}).serve_forever()".replace("{}", "-1" if "--second" in sys.argv else "1")


def say(t: talk.Talk, text: str) -> str:
    began, said, first = time.perf_counter(), [], 0.0
    a = t.ask({"text": text, "test": True})
    while True:
        if a["said"] and not (a["later"] and not a.get("goes_on")):
            first = first or time.perf_counter() - began
            said.append(a["said"])
        if not a["later"]:
            break
        a = t.ask({"later": a["later"]})
    print(f"\n> {text}   [{a['by'] or 'here'}, first sentence after {first:.1f} s, all after {time.perf_counter() - began:.1f} s]\n  {' '.join(said) or a['do']}", flush=True)
    return " ".join(said)


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--second"] or ["world"]
    topics = []
    while args:
        a = args.pop(0)
        topics += WORLD if a == "world" else [[f"Read the entry about {args.pop(0)}"]] if a == "entry" else [a.split(" / ")]
    url, secret = general.router()
    general.router = lambda: (f"http://127.0.0.1:{PORT}", secret)
    same, dropped = further.same, []
    further.same = lambda s, heard: same(s, heard) and (dropped.append(s) or True)
    with tempfile.TemporaryDirectory(prefix="merlin-deeper-", ignore_cleanup_errors=True) as d:
        own = subprocess.Popen([str(ROOT / ".venv" / "Scripts" / "python.exe"), "-c", ROUTER], cwd=ROOT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        private = None
        try:
            cfg = {**config.load(), "vault": str(Path(d) / "vault"), "backup_password": "", "vault_copies": []}
            private = Private(cfg)
            private.vault.hold()
            private.store = store = Hidden.take(private.vault, Path(d) / "cache.sqlite")
            if any("Read the entry" in q[0] for q in topics):
                host = urllib.request.urlparse(cfg["hub"]).hostname
                store.put("merlin", inside.merlin(cfg, Reader([host])), True)
            t = talk.Talk(cfg, store, private, brain.choose(cfg))
            for _ in range(100):
                try:
                    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{PORT}/health", headers={"X-Merlin-Secret": secret}), timeout=2).read()
                    break
                except OSError:
                    time.sleep(0.2)
            for questions in topics:
                t.forget()
                heard = [say(t, q) for q in questions]
                for _ in range(3):
                    dropped.clear()
                    time.sleep(min(8.0, len(heard[-1].split()) / 3))  # he is still being listened to
                    new = say(t, "Go deeper")
                    done, last = general.WORLD.sentences(new)
                    for s in [*done, last.strip()]:
                        if s and same(s, heard) and "Sir, but" not in s:
                            print(f"  !! REPEATS: {s}")
                    print(f"  (dropped: {' | '.join(dict.fromkeys(dropped)) or 'nothing'})", flush=True)
                    heard.append(new)
                print("\n" + "=" * 100)
        finally:
            time.sleep(1.5)  # it is still keeping the last answer
            own.terminate()
            own.wait(10)
            if private and private.vault._hold:
                private.vault._hold.close()  # or the folder can't be removed


if __name__ == "__main__":
    main()
