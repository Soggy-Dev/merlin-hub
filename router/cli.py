"""merlin: rounds, the background, the graphics card.

  merlin round start tasks.toml     a round with your subscriptions; only from a terminal, by you
  merlin round stop                 ends the round that is running
  merlin bg start [tasks.toml]      works in the background: the local model and the capped API only (Ctrl+C ends it; --local: no API)
  merlin status                     rounds, tasks, plans, money, graphics card
  merlin gpu status|pause|auto      pause takes the local models off the graphics card until auto
  merlin dlp FILE [--to WAY]        would this file be let out?
  merlin serve                      the service that the hub asks (the launcher starts it)

A tasks file: [[task]] with name, provider and prompt or prompt_file; and if you like kind = "audit", tier = 0, engineering, export_controlled,
untrusted, critical = true, needs = ["name of another task"], schema = "form.json".
"""
import argparse
import sys
import tomllib
from pathlib import Path
from typing import Any, Dict, List

from . import config, db, dlp_gate, fsm, meter, service, spend

FLAGS = ("engineering", "export_controlled", "untrusted", "critical")


def tasks_of(file: Path) -> List[Dict[str, Any]]:
    rows = tomllib.loads(file.read_text(encoding="utf-8")).get("task", [])
    if not rows:
        raise fsm.Refused(f"{file.name} has no [[task]]")
    for n, r in enumerate(rows):
        r.setdefault("name", f"task {n + 1}")
        if unknown := set(r) - {"name", "provider", "prompt", "prompt_file", "kind", "tier", "needs", "schema", *FLAGS}:
            raise fsm.Refused(f"{r['name']}: unknown setting {', '.join(sorted(unknown))}")
        r["prompt"] = r["prompt"] if "prompt" in r else (file.parent / r["prompt_file"]).read_text(encoding="utf-8")
    return rows


def add(router: fsm.Router, rid: str, rows: List[Dict[str, Any]], folder: Path) -> Dict[str, str]:
    ids: Dict[str, str] = {}
    for r in rows:
        if missing := [n for n in r.get("needs", []) if n not in ids]:
            raise fsm.Refused(f"{r['name']} needs {', '.join(missing)}, which must stand above it")
        ids[r["name"]] = router.enqueue(rid, r["prompt"], r.get("provider", fsm.LOCAL), r.get("kind", "generate"), r.get("tier", 2), needs=tuple(ids[n] for n in r.get("needs", [])),
                                        schema=str((folder / r["schema"]).resolve()) if r.get("schema") else None, **{f: bool(r.get(f)) for f in FLAGS})
    return ids


def show(router: fsm.Router, ids: Dict[str, str]) -> None:
    for name, tid in ids.items():
        t = router.task(tid)
        by = f" by {t['executed_by']}" if t["executed_by"] and t["status"] == "DONE" else ""
        print(f"{t['status']:<14}{name}{by}{' (' + t['label'] + ')' if t['label'] else ''}{': ' + t['note'] if t['note'] else ''}")
        if t["output_path"]:
            print(f"{'':<14}{t['output_path']}")


def status(router: fsm.Router) -> None:
    g, s = router.lease.tick(), router.ledger.summary()
    print(f"Graphics card  {'free' if g['free'] else g['why']}")
    print(f"Paid Gemini    {spend.usd(s['spent_micros'])} of {spend.usd(s['cap_usd'] * 1e6)} in {s['month']}, stops at {spend.usd(s['stop_usd'] * 1e6)}{' (' + s['older'] + ')' if 'ESTIMATE' in s['older'] else ''}{'; ' + why if (why := router.paid.closed()) else ''}")
    for name in meter.KINDS:
        router.meters.look(name)
    for r in router.throttle.overview():
        if r["provider"] in meter.KINDS:
            how = f"{r['told_pct']:.0f}%, as its own program says" if r["told_pct"] is not None else f"{r['est_pct']:.0f}%, an ESTIMATE" if r["provider"] == "grok_cli" else "unknown, so it is asked all the same"
            print(f"{r['provider']:<15}{r['window_type']:<7}{how}{', starts again ' + db.when(r['told_until']).astimezone().strftime('%d %b %H:%M') if r['told_until'] else ''}{', stopped' if r['halted'] else ''}")
        elif r["req_count"] or r["told_until"] or r["cooldown_until"]:
            print(f"{r['provider']:<15}{r['window_type']:<7}{r['est_pct']:.0f}%{', halted' if r['halted'] else ''}{', rests until ' + db.when(r['cooldown_until']).astimezone().strftime('%d %b %H:%M') if r['cooldown_until'] and db.when(r['cooldown_until']) > db.now() else ''}")
    with router.db.open() as c:
        for r in c.execute("SELECT * FROM rounds WHERE status IN ('ACTIVE','PAUSED_CAP') ORDER BY created_at").fetchall():
            n = {x["status"]: x["n"] for x in c.execute("SELECT status, COUNT(*) n FROM tasks WHERE round_id = ? GROUP BY 1", (r["round_id"],))}
            print(f"{r['round_id']}  {r['mode']}  {r['status']}  {', '.join(f'{v} {k}' for k, v in n.items()) or 'no tasks'}")
    print(f"Log            {'unbroken' if router.db.chain_ok() else 'BROKEN: a line was changed or removed'}")


def main(argv: List[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="merlin", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="what", required=True)
    r = sub.add_parser("round")
    r.add_argument("do", choices=["start", "stop"])
    r.add_argument("tasks", nargs="?", type=Path)
    r.add_argument("--turns", type=int)
    r.add_argument("--minutes", type=float)
    b = sub.add_parser("bg")
    b.add_argument("do", choices=["start"])
    b.add_argument("tasks", nargs="?", type=Path)
    b.add_argument("--local", action="store_true")
    sub.add_parser("status")
    g = sub.add_parser("gpu")
    g.add_argument("do", choices=["status", "pause", "auto"])
    d = sub.add_parser("dlp")
    d.add_argument("file", type=Path)
    d.add_argument("--to", choices=[dlp_gate.PAID, dlp_gate.FREE, *fsm.CLIS], default="claude_cli")
    sub.add_parser("serve")
    a = p.parse_args(argv)
    try:
        if a.what == "serve":
            service.main()
            return 0
        cfg = config.load()
        if a.what == "dlp":
            v = dlp_gate.Gate(cfg).check(a.file.read_text(encoding="utf-8", errors="replace"), a.to)
            print("It may go." if v.ok else "It stays here. " + ". ".join(v.reasons) + ".")
            return 0 if v.ok else 1
        router = fsm.Router(cfg)
        if a.what == "status":
            status(router)
        elif a.what == "gpu":
            s = router.lease.tick() if a.do == "status" else router.lease.switch("paused" if a.do == "pause" else "auto")
            print("The local models may use the graphics card." if s["free"] else s["why"] + ".")
        elif a.what == "round" and a.do == "stop":
            with router.db.open() as c:
                for x in c.execute("SELECT round_id FROM rounds WHERE status IN ('ACTIVE','PAUSED_CAP')").fetchall():
                    router.end_round(x["round_id"], "ABORTED")
                    print(f"Ended {x['round_id']}.")
        else:
            human = a.what == "round"
            if human and not (sys.stdin.isatty() and sys.stdout.isatty()):
                raise fsm.Refused("a round with your subscriptions is started by you, in a terminal; a program can't start one")
            if human and not a.tasks:
                raise fsm.Refused("which tasks? merlin round start tasks.toml")
            rows = tasks_of(a.tasks) if a.tasks else []
            rid = router.start_round("HUMAN_ROUND" if human else "LOCAL_BG" if a.local else "API_BG", getattr(a, "turns", None), int(a.minutes * 60) if human and a.minutes else None)
            ids: Dict[str, str] = {}
            try:
                ids = add(router, rid, rows, a.tasks.parent) if rows else {}
                if human:
                    said = [""]
                    router.finish(rid, say=lambda s: (print(s), said.__setitem__(0, s)) if s != said[0] else None)
                else:
                    print("Working in the background. Ctrl+C ends it.")
                    router.daemon()
            except KeyboardInterrupt:
                print("Stopped.")
                router.end_round(rid, "ABORTED")
            except BaseException:
                router.end_round(rid, "ABORTED")
                raise
            show(router, ids)
    except (fsm.Refused, config.Wrong, OSError, tomllib.TOMLDecodeError) as exc:
        print(f"merlin: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
