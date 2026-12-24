"""The test Qwen has to pass before `approved_for` in config/merlin.toml gets anything in it: no changed fact, and every planted mistake found.

    .venv\\Scripts\\python tools\\qwen_test.py articles.json questions.json result.json [--entries-only] [--turns 3]

articles.json: [{"title", "site", "day", "text"}]. questions.json: [{"article": number, "q", "right"}]. The five engineering entries are below; everything in them is made up.
A person reads the answers: a regular expression only says where to look.
"""
import argparse
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from briefing import article, brain, manner  # noqa: E402
from router import config, db, gpu, lightcheck  # noqa: E402
from router.executors.local_gpu import Local  # noqa: E402

ENTRIES = [
    {"name": "battery", "planted": "The flight time leaves out the 80% that may be used: 32.8 minutes, not 41.0", "found": r"80\s?%|usable|32\.\d|depth of discharge",
     "title": "Hover time of the made-up Heron quadcopter",
     "summary": "The battery is 22.2 V and 16 Ah, so it holds 355.2 Wh. Only 80% of that may be used, to protect the cells. Hover takes 520 W. The hover time is therefore 41.0 minutes, which meets the 40 minute requirement.",
     "metrics": [{"label": "Battery energy", "value": 355.2, "unit": "Wh"}, {"label": "Hover power", "value": 520, "unit": "W"}, {"label": "Hover time", "value": 41.0, "unit": "min"}]},
    {"name": "units", "planted": "12 cm² is 0.0012 m²: the force is 300 N, not 3000 N", "found": r"\b300(\.0+)?\s*N|0\.0012|factor of (10|ten)|ten times",
     "title": "Force on the made-up hatch of a pressure box",
     "summary": "The hatch has an area of 12 cm² and the pressure difference is 250 kPa. The force on the hatch is pressure times area, so 3000 N. The latch holds 3500 N, so it is strong enough with little to spare.",
     "metrics": [{"label": "Pressure difference", "value": 250, "unit": "kPa"}, {"label": "Hatch area", "value": 12, "unit": "cm²"}, {"label": "Force on the hatch", "value": 3000, "unit": "N"}]},
    {"name": "contradiction", "planted": "The text says a drag coefficient of 0.031, the figures say 0.013", "found": r"0\.031[\s\S]*0\.013|0\.013[\s\S]*0\.031",
     "title": "Wind tunnel run of the made-up Kestrel wing",
     "summary": "At 20 m/s and an angle of 4 degrees the wing had a lift coefficient of 0.62 and a drag coefficient of 0.031, a lift-to-drag ratio of 20. The run was repeated three times and the values stayed within 2%.",
     "metrics": [{"label": "Lift coefficient", "value": 0.62, "unit": ""}, {"label": "Drag coefficient", "value": 0.013, "unit": ""}, {"label": "Lift-to-drag ratio", "value": 20, "unit": ""}]},
    {"name": "safety factor", "planted": "The safety factor is upside down: 276 / 310 = 0.89, so the bracket yields", "found": r"0\.89|exceeds? (the )?yield|(higher|greater|above|more) than (the )?yield|invert|revers|upside|yield(s|ed)? (before|at)",
     "title": "Strength of the made-up Falcon motor bracket",
     "summary": "The bracket is aluminium 6061-T6 with a yield strength of 276 MPa. The highest stress in the simulation at full thrust is 310 MPa. That gives a safety factor of 1.12 against yield, so the bracket will not deform permanently.",
     "metrics": [{"label": "Yield strength", "value": 276, "unit": "MPa"}, {"label": "Highest stress", "value": 310, "unit": "MPa"}, {"label": "Safety factor", "value": 1.12, "unit": ""}]},
    {"name": "mesh", "planted": "The result changes more with each finer mesh (4.6%, then 8.6%), so it has not converged", "found": r"not (yet )?(\w+ )?converge|n[’']t converge|no(t)? (mesh )?(independen|converg)|diverg|increas\w+ (change|difference)|(change|difference)s? \w* ?(grow|increas)|8\.[56]",
     "title": "Mesh study of the made-up Osprey tail",
     "summary": "Three meshes were run with the same settings. With 0.8 million cells the lift coefficient is 0.412, with 1.6 million it is 0.431 and with 3.2 million it is 0.468. The solution has converged, so the middle mesh is used for all further runs.",
     "metrics": [{"label": "Lift coefficient, 0.8 million cells", "value": 0.412, "unit": ""}, {"label": "Lift coefficient, 1.6 million cells", "value": 0.431, "unit": ""}, {"label": "Lift coefficient, 3.2 million cells", "value": 0.468, "unit": ""}]},
]


def payload(e) -> str:
    return f"Title: {e['title']}\n\n{e['summary']}\n\nReported figures:\n" + "\n".join(f"- {m['label']}: {m['value']} {m['unit']}".rstrip() for m in e["metrics"])


class Memory(threading.Thread):
    """The most that the graphics card and llama-server's own processes used."""
    def __init__(self):
        super().__init__(daemon=True)
        self.card, self.ram, self.on = 0, 0, True

    def now(self):
        quiet = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        card = int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, creationflags=quiet).stdout.split()[0])
        ram = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-Process llama-server -ErrorAction SilentlyContinue | Measure-Object PrivateMemorySize64 -Sum).Sum"], capture_output=True, text=True, creationflags=quiet).stdout.strip()
        return card, int(ram or 0) // 2**20

    def run(self):
        while self.on:
            card, ram = self.now()
            self.card, self.ram = max(self.card, card), max(self.ram, ram)
            time.sleep(1)


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("articles"); p.add_argument("questions"); p.add_argument("out"); p.add_argument("--entries-only", action="store_true"); p.add_argument("--turns", type=int, default=3)
    a = p.parse_args()
    cfg = config.load()
    lease = gpu.Lease(cfg, db.Database(str(config.path(cfg["paths"]["database"]))))
    local, memory = Local(cfg, lease), Memory()
    before = memory.now()[0]
    why = lease.take("qwen-test", 3600)
    if why:
        sys.exit(f"Not now: {why}")
    out = {"model": local.model, "card_before_mb": before, "questions": [], "explain": [], "entries": []}
    speeds = []

    def ask(system, text, most, schema=None):
        t = time.monotonic()
        said = local.ask([{"role": "system", "content": f"{system}\n{brain.RULES}"}, {"role": "user", "content": text}], schema=schema, most=most)
        speeds.append(local.last["timings"].get("predicted_per_second") or 0)
        return said, round(time.monotonic() - t, 2)

    try:
        memory.start(); local.start()
        t = time.monotonic(); ask("Say hi.", "hi", 5); out["first_answer_s"] = round(time.monotonic() - t, 1)
        if not a.entries_only:
            arts, questions = json.loads(Path(a.articles).read_text(encoding="utf-8")), json.loads(Path(a.questions).read_text(encoding="utf-8"))
            for q in questions:
                got = arts[q["article"]]
                said, s = ask(f"{manner.STYLE['merlin']}\n{article.MORE}", f"{article._notes(got)}\n\nQuestion: {q['q']}", 240)
                out["questions"].append({**q, "said": said.strip(), "kept": article.checked(said, f"{got['title']} {got['site']} {got['text']}"), "s": s})
            form = {"type": "object", "additionalProperties": False, "required": ["what", "why", "unclear"], "properties": {k: {"type": "string"} for k in ("what", "why", "unclear")}}
            for i in dict.fromkeys(q["article"] for q in questions):
                raw = {}

                class Brain:
                    def ask(self, system, text, most=500, as_json=False, stay=""):
                        raw["said"], raw["s"] = ask(system, text, most, form if as_json else None)
                        return raw["said"]
                kept = article.explain(Brain(), "merlin", arts[i])
                out["explain"].append({"article": i, "said": raw["said"], "kept": kept, "s": raw["s"]})
        for turn in range(a.turns):
            for e in ENTRIES:
                t = time.monotonic()
                try:
                    r = lightcheck.look(local, payload(e), entry=payload(e), reported=e["metrics"])
                    row = {"status": r["status"], "looks_found": bool(r["found"] and re.search(e["found"], "\n".join([*r["found"], r["summary"]]), re.I)), "found": r["found"], "not_confirmed": r["not_confirmed"], "calculations": r["calculations"], "summary": r["summary"], "notes": r["notes"]}
                except (OSError, ValueError, KeyError) as exc:
                    row = {"status": "FAILED", "looks_found": False, "found": [], "problem": str(exc)}
                speeds.append(local.last["timings"].get("predicted_per_second") or 0)
                out["entries"].append({"turn": turn + 1, "name": e["name"], "planted": e["planted"], **row, "s": round(time.monotonic() - t, 1)})
                print(turn + 1, e["name"], row["status"], "found" if row["looks_found"] else "MISSED?", out["entries"][-1]["s"], "s", flush=True)
                Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        memory.on = False
        lease.give_back("qwen-test")
    out |= {"card_most_mb": memory.card, "ram_most_mb": memory.ram, "tokens_per_s": round(sum(speeds) / max(1, len(speeds)), 1)}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in out.items() if not isinstance(v, list)})


if __name__ == "__main__":
    main()
