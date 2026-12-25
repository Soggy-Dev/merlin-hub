# M.E.R.L.I.N. hand-off

Updated 2026-12-24, night. This file is public, like the whole repo. On the owner's computer, read `local/HANDOFF-private.md` next: private notes, open security findings and the history. How everything works is in `README.md`.

- **Branch**: `phase0`, pushed, not merged, no pull request. `main` is older. Merge only when the owner asks.
- **State**: everything below runs on the owner's computer. The last code change is `c363b03`.

## Done
- **Router** (`router/`, port 8790): checks everything before it leaves this computer, keeps count of each plan, and gives the graphics card to games first.
- **Plans** (`router/ask.py`): Claude, Codex, Gemini (`agy`) and Grok through their official programs. Everyday audits go to Gemini's plan first, then the free key. Second opinions only when a button is pressed. Grok does live research and never gets own designs, code, money or keys.
- **Voice**: the hall listens for a name while it is open, and he can be interrupted.
- **General questions** (`c363b03`): `briefing/general.py` sorts them, `backend/world.py` holds the instructions, `Asker.general` in `router/ask.py` sends them.
  - Own data first. Easy ones: Gemma on this computer. Exact facts: Gemini's plan, then the free key. Recent things: a live search by Gemini, then Grok. Never Claude, ChatGPT or the paid key.
  - Only the question leaves, after the comparison with own designs and the DLP check.
  - Last full run of `tools/twenty_questions.py`: 19 of 20 answered. The live one was refused because testing had used up the hub's 5-hour allowance.

## Left
1. **Live questions**: ask one ("Who won the last Formula One race?") once the allowance is free. The quick model was changed from `gemini-helium-low` to `gemini-helium-medium` after the last live answer in the hall, and Grok as the second choice has only been tested with made-up answers.
2. **Codex** as a second opinion has never been tried for real: `.venv\Scripts\python tools\try_cli.py codex`. When: see the private notes.
3. **The owner's own voice**: all timings come from a computer voice.
4. **A real game**: the pause was only tested with a stand-in.
5. **Phase 3** (Graphify's ignore files only) starts when the owner says "start Phase 3".

## Good to know
- **Testing uses the allowance.** `[windows]` in `config/merlin.toml` is the hub's own cautious guess: 400,000 tokens in 5 hours for Gemini's plan, 200,000 for Grok's. A question that is looked up costs about 12,000 to 15,000. At 70% simple facts move to the free key and the rest is kept for live questions; at 85% nothing is sent until it is below 60%. The free key answers 10 general questions a day (`MERLIN_GENERAL_PER_DAY`).
- **The first lookup after a restart is slow**: up to about 30 seconds, later ones mostly 7 to 14.
- **Small models are sure of themselves when they are wrong.** That is why code (`general.level`) decides what is looked up, not the model.
- **Gemini's program can't have its web search turned off.** Audits and second opinions are only told not to use it.
- **Some questions never leave**: words about weapons or the military, or about the owner's kind of finances. Gemma answers, or he says it stays here.
- **Windows needs about two seconds to refuse a closed port.** Check with a short timeout first, as `unload_qwen` in `router/gpu.py` does.
- **Qwen is off** (`approved_for = []`): it changed facts in its test.
- Don't search the whole folder with `grep -r`: `node_modules` takes minutes. `git grep` is quick.

## Run and test
The desktop icon starts everything. After a change, restart what changed:

| Changed | What to do |
|---|---|
| `router/`, `config/`, `backend/world.py` | restart the router |
| `briefing/` | restart the briefing |
| `backend/` | `docker compose up -d --build backend` |
| `frontend/` | stop the hall and start it with the icon, which builds it again |

`local/dev/restart.ps1 router` or `briefing` does the first two; start it with `Start-Process`, not through a pipe.

| Tests | Command | Last result |
|---|---|---|
| Router | `.venv\Scripts\python -m pytest -q tests` | 164 passed |
| Hub | `bash local/dev/hubtests.sh v2`, then `v1` | 213 each, 27 skipped |
| Briefing and voice | `bash local/dev/brief.sh` | 239 passed |
| Hall | `cd frontend; npm test; npx tsc --noEmit` | 50 passed, no type errors |

`local/dev/` is only on the owner's computer. Without it: `python -m unittest briefing.tests.test_talk` and the other files in `briefing/tests`, and `docker compose exec backend python -m unittest discover -s tests`.

## Never publish
`local/`, `frontend/public/models/mine/`, `design-refs/`, `CLAUDE.md`, `.env`, `.env.agents`. Git ignores them all. No real design figures, project names, amounts or private questions in code, tests, commit messages or this file: examples are made up. Before each commit, look at `git diff --cached --name-only` and run Betterleaks over the staged changes.
