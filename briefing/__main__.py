"""python -m briefing            answers the hall and reads the sources on their schedule
python -m briefing now        reads every source once and says how it went
python -m briefing brief      writes today's brief and prints it
python -m briefing ask "..."  answers one question
python -m briefing check-brain   tests that the Antigravity CLI can't write files
python -m briefing recover    opens the private files on a new computer, with the password of your backups"""
import sys
import time

from . import brain, config, server, write
from .private import Private
from .store import Store
from .vault import Locked, Vault


def main(args) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    cfg = config.load()
    cfg["data_path"] = str(config.path(cfg["data"]))
    store, mind = Store(config.path(cfg["data"]) / "cache.sqlite"), brain.choose(cfg)
    what = args[0] if args else "serve"
    if what == "serve":
        try:
            private = Private(cfg)
        except (Locked, ImportError) as e:  # the public part still works
            private = None
            print(f"[briefing] private pages are off: {e}", flush=True)
        s = server.serve(cfg, store, mind, private)
        s.worker.start()
        print(f"[briefing] on http://127.0.0.1:{cfg['port']}, this computer only", flush=True)
        s.serve_forever()
    elif what == "now":
        t = time.time()
        for name, said in server.refresh(cfg, store, force=True).items():
            print(f"{name:10} {said}")
        print(f"{time.time() - t:.0f} s")
    elif what == "brief":
        b = write.morning(cfg, store, mind)
        for s in b["sections"]:
            print(f"\n{s['title']}")
            for i in s["lines"]:
                print(f"  - {i['text']}" + (f"  ({i['note']})" if i.get("note") else ""))
        print(f"\nSilent sources: {', '.join(b['silent']) or 'none'}. {b['without_model']}")
    elif what == "ask" and len(args) > 1:
        a = write.answer(cfg, store, mind, " ".join(args[1:]))
        print(a.get("why") or a["answer"])
        for n in a["notes"]:
            print(f"  [{n['n']}] {n['source']}: {n['title']}")
    elif what == "recover":
        if not cfg["backup_password"]:
            print("Name the file with your backup password as `backup_password` in local/briefing.json first.")
            return 2
        print(Vault.recover(config.path(cfg["vault"]), config.path(cfg["backup_password"])))
    elif what == "check-brain":
        print(brain.Antigravity(cfg).check())
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
