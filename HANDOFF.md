# M.E.R.L.I.N. hand-off

Updated 2026-12-25, midday. This file is public, like the whole repo. On the owner's computer, read `local/HANDOFF-private.md` next: private notes, open security findings and the history. How everything works is in `README.md`.

- **Branch**: `phase0`, pushed, not merged, no pull request. `main` is older. Merge only when the owner asks.
- **State**: everything below runs on the owner's computer. **Except** the topic names and the private limits (last job below): the hub and the router that run now are still the old ones, see "Left", 0.

## Done
- **Router** (`router/`, port 8790): checks everything before it leaves this computer, keeps count of each plan, and gives the graphics card to games first.
- **Plans** (`router/ask.py`): Claude, Codex, Gemini (`agy`) and Grok through their official programs. Everyday audits go to Gemini's plan first, then the free key. Second opinions only when a button is pressed. Grok does live research and never gets own designs, code, money or keys.
- **Voice**: the hall listens for a name while it is open, and he can be interrupted.
- **General questions**: `briefing/general.py` sorts them, `backend/world.py` holds the instructions, `router/quick.py` asks the free key, `Asker.spoken` and `Asker.general` in `router/ask.py` check and send.
  - Own data first. Advice, jokes, chat, capitals and famous dates: Gemma on this computer; code checks her capitals and dates against `briefing/known.py`. All other facts: `gemini-3.5-flash-lite` on the free key, streamed, spoken from the first full sentence on. "Go deeper" the same way. Backup: Gemini's plan, then Gemma, and he says so when the free key is used up. Recent things: a live search by Gemini, then Grok. Never Claude, ChatGPT or the paid key.
  - Only the question leaves, and only after the comparison with own designs and the DLP check have both finished. They run side by side, and meanwhile the line to Google is opened with nothing sent on it.
  - The hub's own way for general questions (`/api/general`, `MERLIN_GENERAL_PER_DAY`) is gone.
  - Last full run of `tools/twenty_questions.py`, all new answers: 19 of 20 answered, the answer itself after 1.2 to 4.3 s, no wrong fact found. Before: up to 29.4 s. The live question was refused by the tests' own limit: Gemini's plan was above 80%, and one search by Grok can take more than half of its 5 hours. Asked by the owner it would go to Grok.

- **The job of 2026-12-24, late** (seven parts, each committed on its own):
  1. **Free Gemini key, done**: `[free_key]` counts every request of a Google day together (spoken, second model, audits, "think harder"). The last ones of a day are for spoken questions, and audits wait. `/usage` on the router, `/api/usage` on the hub, shown on Gemini's card by `components/hall/Allowance.tsx`.
  2. **Grok, done**: one run per question (`Asker._once`; the same research question again within a day is refused, a live one within an hour gets the same answer), 8 steps at most, no retries (left alone, Grok repeats a failed request up to 15 times). A run without an answer counts too. Today's tokens are on his card. Not yet tried with the real Grok, because no test calls were wanted. The calls of Dec 24, 23:39 to 23:41 UTC did not come from M.E.R.L.I.N.: see the private notes, corrected on Dec 25.
  3. **Natural voice, done** (same voice): `briefing/units.py` and `words.py` turn every number and unit into words, rounded for the ear and by context ("60 nm" with a motor is newton meters); the screen keeps the exact value. `voice.pieces` cuts only after a sentence, at a comma or before a new clause, each voice has one steady loudness, and the hall hands the pieces to the sound card ahead of time (`voice.ts`). The instructions in `backend/world.py`, `general.py` and `manner.EAR` ask for connected sentences and what a number means. Eight threads instead of six make up for the longer first piece: first sound of a general answer 0.94 s instead of 0.83. Ten answers before and after are in `local/voice-samples/`.
  4. **Preload, done**: `briefing/warm.py` loads ears, voice and model when the icon starts M.E.R.L.I.N., tries each once and keeps them; about 20 s after the briefing starts he is ready, and the hall and the opening say "Ready". The card is given back for a solver, a game, the pause switch or less than 1.2 GB of free memory, and the model comes back by itself. The big find: the hub asked the same model with another context (4096 instead of 8192), or the smaller Gemma, and each time Ollama loaded anew for 12 s. `backend/local_model.py` now uses whichever is loaded, with the same context. The hall changes to light mode at 97 % of memory instead of 90.
  5. **Less load, done** (`tools/load.py`, rows in `local/measurements/load.jsonl`): the hall drew up to 165 pictures a second on a 165 Hz screen. Now at most 60, 30 after 8 s without a touch, 20 after three minutes, none when hidden: 59 % of the graphics chip before, 19 % after, half a minute after opening. The dashboard's container runs the finished pages instead of a development server: 858 MB before, 60 after; after a change it needs `docker compose up -d --build frontend`. The vault keeps its files, so going in again fetches nothing. Speech and hearing were on the processor already and stay there. Tried and left out: the voice without its memory arena (390 MB less, 40 % slower), the model file mapped into memory (no gain).
  6. **Nemotron 3.5 Bolt E4B, tested, not used**: Gemma stays until the owner has listened, see the job of 2026-12-25, which corrects the first count of wrong facts. With the instructions in use now: Gemma 0.46 s an answer and about 110 tokens a second, Nemotron 0.49 s and 73; 4.6 and 3.4 GB of the card. The file and a Modelfile are in `C:\models\nemotron-bolt`; `ollama create nemotron-bolt:e4b -f Modelfile` there takes 40 s, then set `brain.smart.model` in `local/briefing.json`. Answers: `local/nemotron-test/`.
  7. **Light mode, done** (`frontend/app/hall/light/`): the orb from inside on a plain canvas, no three.js. `components/hall/web.ts` places the entries (a cluster and a colour per topic, in a circle) and finds the links (rare words in common); `Inside.tsx` paints what stands still once and adds only what moves, at most 30 pictures a second, none when idle, reading or hidden. `Mic` takes typed questions through its `typed` prop, and `loud.does` in `music.ts` tells the orb whether he listens, thinks or talks. `board.ts` was split: `slates.ts` holds what needs no 3D, and `tests/light.test.cjs` fails if 3D gets in. The hall's own cursor is off there, because it had the page put together 165 times a second. The same window with 70 made-up entries (`local/measurements/window.jsonl`), hall against light mode: mouse moving 24.7 and 2.5 % of the graphics chip, idle 15.6 and 1.6 %, memory about 1,900 and 490 MB, video memory 657 and 141 MB. While Merlin thinks, light mode takes 20 %. Picture: `local/screenshots/light-mode.png`.

- **The job of 2026-12-25** (five parts):
  1. **Docker, done**: `~/.wslconfig` holds `memory=3GB` (there was none before; delete it and restart Docker to undo). The containers use about 0.3 GB without file cache, the whole Linux system 1.2 GB. After the restart all five run and every table of the database is the same as before. A full build of the dashboard's image passes under the cap. Docker's containers have no restart policy: after a restart of Docker by hand, start them with the icon.
  2. **What Grok saw on Dec 24**: private notes. No key has to be replaced.
  3. **Gemma against Nemotron, waits for the owner's ears**: Gemma's "last race" answer, first counted as wrong, was right (a lucky guess: it can't know). With the old wording each model is wrong on the neutral point, and Nemotron also on whom Iron Man fights. The local instructions (`general.RULES`) make both of them choppy, 6 to 7 words a sentence. A new wording with examples (`talk4` in `local/dev/ear.py`) gives 14 words for Nemotron and 16 for Gemma, and hardly a sentence under 8. A list of joining words made Nemotron worse. It costs time: Gemma 0.62 s an answer, Nemotron 0.74. Wrong or crooked with it: Nemotron on the end of Iron Man and slightly on the neutral point, and it refused 1929 although it knew it; Gemma on why Canberra was chosen and on the order in which a bill is signed. Ten pairs of clips are in `local/voice-samples/gemma-or-nemotron/`, the key in a file of its own there. Nothing was switched, and the new wording is **not** in use yet.
  4. **Hall crash, done**: `briefing/hall_window.py` looks at the hall's Edge every 5 s (about 15 ms). When its page crashes, the exit code, the memory of the last five minutes and the card go into `%LOCALAPPDATA%\MERLIN\hall-crashes.jsonl`, and the launcher opens the hall again (`merlin.ps1 -Again`), once until the owner opens it anew. Errors inside the page (`app/hall/error.tsx`) and a lost picture report to `POST /crash` and count together with it. Tried with a separate Edge window that was made to crash, and with a page that fails on purpose; the launcher's `-Again` itself has not run yet, because the owner's hall was open.
  5. **Size of `phase0` against `main`** for a review: `git diff --shortstat main...phase0`. The review was not started.

- **The job of 2026-12-25, midday** (three parts):
  1. **Graphify, done**: `.graphifyignore` is in Git, `graphify-out/` stays out. The map is made without an AI model: `graphify extract . --code-only`. Use it with function names (`graphify explain _sent_topic`), not with sentences, and check the code: it knows neither web requests between programs nor conditions.
  2. **Topic names, done**: the topic of an entry may be called `domain` or `division`, through the local server, connected apps and the JSON way. The rule is `_sent_topic` in `backend/main.py`: division counts if both came; one that isn't a topic is logged as `[topics] WARNING`, and the entry is sorted as usual. Before, connected apps got no word that their `domain` was ignored, and a wrong `division` was refused. The entries this may have touched are listed in `local/topic-check-20261225.md`; none was moved.
  3. **Private limits, done**: the spending cap, the usage limits and the game folders are in `local/settings/merlin.toml`. `router/settings.py` puts them over `config/merlin.toml`, which now holds low examples that count when the private file is missing or broken. The hub asks the router for the money limits (`/limits`, `limits()` in `backend/spend.py`), because no container may see `local/`: `briefing/proof.py` checks that. Together the two files give exactly the settings of before. Tests use made-up limits. The most that can be approved for one audit is the month's cap from the same place (`api_run_audit` in `backend/main.py`), and the low one while the router hasn't said the owner's.

## Left
0. **Start the new hub and router**: `docker compose up -d --build backend`, then stop and start M.E.R.L.I.N. with its icons. The icon alone doesn't build the hub. Do both together: an old hub that is only restarted reads the low example limits.
1. **The owner chooses A or B** (part 3 of the morning's job). Then put the wording into `general.RULES` for the chosen model, run the briefing's tests and time it again.
2. **Live questions on the plan**: ask one ("Who won the last Formula One race?") once the allowance is free. The hub now stops waiting for `agy` as soon as its answer is there, which should save up to 5 s; that is tested only with a stand-in program. The quick model was changed from `gemini-helium-low` to `gemini-helium-medium` after the last live answer in the hall, and Grok as the second choice has only been tested with made-up answers.
3. **Codex** as a second opinion has never been tried for real: `.venv\Scripts\python tools\try_cli.py codex`. When: see the private notes.
4. **The owner's own voice**: all timings come from a computer voice.
5. **A real game, a real solver and the pause button**: only tested with a stand-in. The hub refuses the button's address to anything but the hall and the dashboard, so it has to be pressed there.
6. **Light mode with the real services**: tried in a browser with made-up entries and answers only. The hall that was running during the job is still the old one: stop and start M.E.R.L.I.N. with its icons, which builds the new one in about a minute. The launcher's new order and "Ready" are seen then for the first time too. The same start switches the watch over the hall's window on.
7. **The hall's crash has no known cause.** It was seen twice, both times in a test browser: once minimised with little memory free, and once on Dec 25 with about 5 GB free, on a page that had already failed on purpose. Twelve repeats with the exit codes watched did not crash. The next one in the real hall is written down.

## Good to know
- **Testing uses the allowance.** `[windows]` is the hub's own cautious guess of what each plan allows; the real numbers are in `local/settings/merlin.toml`. A question that is looked up costs about 12,000 to 15,000. At 70% the rest is kept for live questions; at 85% nothing is sent until it is below 60%. The free key has a daily limit for each of the two fast models and one in all, also guesses.
- **Tests leave at least half to the owner** (`[tests]`): `tools/twenty_questions.py` and `tools/try_cli.py` stop at 50%, and answers are kept in `local/test-answers.json` and played again. Changing `[quick]` or the instructions makes them new. `briefing/tests/__init__.py` cuts the unit tests off from the running router; before that, one of them asked Google for real.
- **Where the 29 seconds went**: `agy` started in 3 s, wrote for 17 to 19 s with all of it waited for, and closed down for 5 s after its answer was there.
- **What a spoken answer costs now**: hearing 0.5 s, checks 0.3 s, Google mostly 0.6 to 1 s (now and then 2 to 4), voice about 1 s on the processor. "One moment, Sir" (1.2 s) is only said when there is no answer after 1.1 s: at 0.8 it often held up an answer that had just come.
- **"Low" thinking is no better than "minimal"** for these short answers and twice as slow (10 questions each, 2 models).
- **A word that is also in the owner's notes costs 1 to 2 s more**, because the notes are searched first ("neutral point").
- **The first lookup after a restart is slow**: up to about 30 seconds, later ones mostly 7 to 14. The model on this computer takes about 15 s to load when the hall has been closed; until then facts go to the free key.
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
| `router/`, `config/`, `local/settings/`, `backend/world.py` | restart the router |
| `briefing/` | restart the briefing |
| `backend/` | `docker compose up -d --build backend` |
| `frontend/` | stop the hall and start it with the icon, which builds it again |

`local/dev/restart.ps1 router` or `briefing` does the first two; start it with `Start-Process`, not through a pipe.

| Tests | Command | Last result |
|---|---|---|
| Router | `.venv\Scripts\python -m pytest -q tests` | 208 passed |
| Hub | `bash local/dev/hubtests.sh v2`, then `v1` | 220 each, 26 skipped |
| Briefing and voice | `bash local/dev/brief.sh` | 260 passed |
| Hall | `cd frontend; npm test; npx tsc --noEmit` | 56 passed, no type errors |

`bash local/dev/all.sh` runs all four side by side in half a minute, and `bash local/dev/commit.sh "<message>"` runs Betterleaks, commits and pushes. `tools/load.py` measures what each part asks of the computer.

`local/dev/` is only on the owner's computer. Without it: `python -m unittest briefing.tests.test_talk` and the other files in `briefing/tests`, and `docker compose exec backend python -m unittest discover -s tests`.

## Never publish
`local/`, `frontend/public/models/mine/`, `design-refs/`, `CLAUDE.md`, `.env`, `.env.agents`. Git ignores them all. No real limits or caps either: they belong in `local/settings/merlin.toml`. No real design figures, project names, amounts or private questions in code, tests, commit messages or this file: examples are made up. Before each commit, look at `git diff --cached --name-only` and run Betterleaks over the staged changes.
