# M.E.R.L.I.N. — Multi-agent Executive Reasoning, Logistics & Intelligence Network

A locally hosted, open-source (**free, with an optional paid key under a monthly cap that you set**) executive auditing, trend-tracking, and intelligence platform built around a collaborative frontier-model environment where independent AI models analyze problems, submit finished work, and have their numbers mathematically audited and cross-checked before decisions reach you.

---

## Architecture
```text
                  YOUR AGENTS (Frontier Models & Repos)
  Claude Desktop / Code (MCP) ──────┐
  ChatGPT Web / Desktop (Action) ───┼──► M.E.R.L.I.N. FastAPI (/api/ingest)
  GitHub Commits (Webhook/Poller) ──┤        │
  Local inbox/ Folder Watcher ──────┘        ▼
                                     1. Unpack ZIPs & parse CSVs (Pandas)
                                     2. Local Vision Triage (Ollama Gemma 4 on GPU — $0)
                                     3. M.E.R.L.I.N. Executive Auditor (Gemini)
                                        • Recalculates every number in code
                                        • Cross-checks the agents' consensus & conflicts
                                        • Tracks multi-run trends in PostgreSQL
                                        • Renders interactive Plotly.js charts
                                        • Suggests next steps → HARD STOP (You decide)
```

---

## Quick Start (Windows 11)
1. Install and open **Docker Desktop** (wait until it says **Engine running**).
2. Extract this repo to `C:\path\to\merlin-hub`, open PowerShell inside it, and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
   ```
3. *(Optional)* Paste your free **Gemini API key** from [aistudio.google.com](https://aistudio.google.com) into `.env` (or leave blank to run 100% locally on Ollama Gemma 4). Engineering work needs a second, paid key there: see [Audit gating](#audit-gating-and-quota-handling).
4. Open **[http://localhost:3000](http://localhost:3000)**.

---

## Connecting your agents (Automatic Push)

### 1. Claude Desktop & Claude Code (Local MCP Server)
Add the snippet from `mcp_server/claude_desktop_config.example.json` to your Claude config:
- **Claude Desktop (Windows):** `%APPDATA%\Claude\claude_desktop_config.json`
- **Claude Code:** Run `claude mcp add merlin python C:\path\to\merlin-hub\mcp_server\merlin_mcp.py`

It reads `MERLIN_INGEST_SECRET` from this repository's `.env`. Restart the client after changing it.
Entries are credited to the app that started it (`clients` in `agents.json`: Claude Desktop, Claude Code, Codex). For any other app, set `MERLIN_AGENT` to an ID from that list.

The topic of an entry may be sent as `domain` or as `division`, from here and from connected apps. If both are sent, `division` counts. One that isn't a topic is logged (`[topics] WARNING` in the hub's log), and the entry is sorted as if none was sent.

Then add one line to your Claude project instructions:
> *"Whenever you finish a CFD run, report, or deliverable, call `submit_to_merlin` with the title, summary, key metrics, and file/ZIP paths."*

### 2. ChatGPT, Claude, Grok and Gemini on the web
They connect through the tunnel with one secret URL each: see **Remote agents (MCP through the tunnel)** below.

### 3. Codex CLI / Local Scripts
```powershell
python connectors/push_to_merlin.py --agent CODEX --title "Wing Section B Rebuild" --summary "Updated Rib 4-6" --files wing_b.zip
```

### 4. GitHub Auto-Sync
Add your repos to `.env`:
```env
GITHUB_REPOS=yourusername/first-project,yourusername/second-project
GITHUB_TOKEN=ghp_optional_for_private_repos
```
M.E.R.L.I.N. automatically ingests new commits and diffs every 60 seconds (or instantly via `POST /api/webhooks/github`; set the webhook's secret on GitHub to `MERLIN_INGEST_SECRET`).

---

## Contributing
MIT Licensed. See [CONTRIBUTING.md](CONTRIBUTING.md) to help expand parsers, connectors, and HUD visualizations!

## Who can reach it

- Ports 3000, 5432 and 8000 listen on this computer only. The tunnel reaches nothing but `/mcp`, and only with an agent's token.
- Browsers: only the pages in `MERLIN_ALLOWED_ORIGINS` (default: ports 3000 and 3100 on localhost) may call the API. Every other website is refused, including one that points its own name at 127.0.0.1.
- Adding an entry needs `X-Merlin-Secret: <MERLIN_INGEST_SECRET>`. The scripts here read it from `.env`; the dashboard asks for it on the first upload and keeps it in that browser. Files dropped in `inbox/` or `handoffs/` need no secret, only access to those folders.
- Reading, archiving, tagging and auditing from this computer need no secret.
- If the local model can't describe an entry's pictures during an audit, the entry says so and the pictures aren't sent.
- The 3D hall runs from its desktop icon (see below), with `npm run hall` in `frontend/` (http://localhost:3100/hall) or at http://localhost:3000/hall.

## Audit gating and quota handling

**Before anything is sent**, the router on Windows checks it for keys, passwords, money and part numbers (see [The router](#the-router)). While the router isn't running, nothing goes to Gemini.

**Which key an entry goes to** (`backend/routing.py`). Google may use what is sent on a free key to improve its products, so:

| Entry | Key | Models |
|---|---|---|
| Engineering, the drone, CAD, CFD, parts (whatever topic it is filed under), the names in `MERLIN_DRONE_WORDS`, or anything unclear | paid (`GEMINI_PAID_API_KEY`) | Gemini Helium; Gemini 4 Neon with **Audit with Neon** |
| Clearly the shop, school, everyday life or software: it has a clear word of that subject, no engineering word, and the local model sees nothing technical | free (`GEMINI_API_KEY`) | Gemini Helium, then Gemini 4 Hydrogen |
| Your own finances (words such as "net worth", and the names in `MERLIN_PRIVATE_WORDS`) | none | never audited |
| Export controlled, or waiting for your answer about it | none | never leaves this PC |

- **Export controlled** is off everywhere until you switch it on: a whole topic under **Settings** (the gear at the bottom left of the hall), one entry on the entry itself. While it is on, no cloud model sees the entry, and Claude, ChatGPT and other agents can't read it or open its files. Also under Settings, and off: **Ask me about entries that mention ITAR, EAR or the military**. With it, such an entry waits for your answer; until then your own Claude and ChatGPT can open its files but not its text, and Gemini gets neither.

- A figure with a unit doesn't make an entry engineering: "the parcel weighs 2 kg" in a shop entry is fine. With a unit in it, though, only the shop, school and everyday life are clear enough for the free key; "the app shows 40 km at 2 kg" stays on the paid one.
- Neither key stands in for the other. When the models of a key are out, busy or fail, the entry becomes `AUDIT_DEFERRED`; an audit it already had stays. No paid key means drone work waits.
- **Spending** (`config/merlin.toml`, one ledger for the hub and the router): at most your cap a month on the paid key, and no new paid audit once `kill_switch_pct` of it is used. Before a request goes out, the most it can cost is set aside; then the real tokens are counted, with what the model thought. An audit that could cost more than `ask_above_usd` asks first. A request Google refuses is sent once more at most; one without an answer isn't repeated and counts in full. What was spent before the count began can be put in as an estimate; it counts, and it is shown as one. If prices change, change them in `config/merlin.toml`. The paid key works only when it differs from the free one and `enabled` under `[metered_api]` is true.
- **Auto-audit** (`MERLIN_AUTO_AUDIT`, default `false`): audits new entries once they are rated Result. Tests, duplicates, noise, archived entries and everything from before it was switched on are left alone. What is put off gets one more try after the daily reset (midnight Pacific time).
- **What counts as verified** (`backend/checks.py`): the model gets this one entry and its files, never other entries. It names the calculation behind each number; the hub does the sum with numbers that stand in the entry. Statements need such a sum or a literal quote from a file. Everything else is listed as "Not confirmed", and then the entry isn't Verified. Changes since the baseline and the run before are worked out here too.
- `MODEL_DAILY_CAPS` stops a model before its daily limit (default: 20 requests each, also on the paid key). Failed requests and retries count, and a restart doesn't reset the count.
- `GET /api/audit/status` shows the month's cost and what is left today. `POST /api/submissions/{id}/audit` runs one audit; only the hall and the dashboard may choose Neon or approve a cost.
- Backend tests: `docker compose exec backend python -m unittest discover -s tests -v`

## The router

`router/` runs on Windows with plain Python and keeps its state in `data/merlin.db` (SQLite). The desktop icon starts it. All models, programs and prices are in `config/merlin.toml`.

- **Your own limits**: that file is public, so its spending cap, usage limits and game folders are low examples. Put yours in `local/settings/merlin.toml`, which Git ignores: the same names, only the ones you change (`[api_cap]`, `[windows.…]`, `[quick]`, `[free_key]`, `[metered_api]`, `[gpu_lease]`). Without that file, or when it can't be read, the low ones count, and the router's log says so. A name that isn't in the public file is left out. No container sees the folder: the hub asks the router at `/limits`, and until the router has answered, the low ones count there too.

- **The check (DLP gate)**: patterns from `config/dlp_patterns.toml`, your own part numbers from `local/dlp_private.toml` (same form, never in Git), and [Betterleaks](https://github.com/betterleaks/betterleaks). When Betterleaks is missing, fails or isn't sure, the answer is no. Money, bank data and export-controlled work never go to any cloud model; CAD and part numbers only to the paid Gemini key, and only for an audit. Pictures are checked by the local model's description of them, not by their pixels.
- **Rounds**: `merlin round start tasks.toml` lets Claude and Codex work with your subscriptions, one task at a time each. Only you can start one, from a terminal. `merlin bg start` works in the background with the local model and the capped paid key only. At the cap, audits go to the local model and other paid work waits.
- **Your subscriptions** (`router/ask.py`): Claude, Codex, Gemini (Antigravity, `agy`) and Grok (Grok Build, `grok`) through their official programs, signed in with your own plans. Each question runs in an empty temporary folder with a time limit, without shell, files or keys, and after the check. A plan that is full, ended or signed out is skipped; nothing is ever bought. How full Gemini's and Grok's plans are is read from their own programs (`agy usage`, `grok usage`; `router/meter.py`), which asks no model anything. `[plan_meter]` says how much of Gemini's to leave alone and from where on Grok is skipped. If Gemini's can't be read it counts as unknown and is asked all the same; for Grok there is an estimate then, and it is called one. Claude's and ChatGPT's are still guessed (`[windows]`). Everyday audits go to Gemini's plan first, then the free key. An open entry has **Second opinion** buttons; nothing is asked until you press one. `python tools/try_cli.py claude|codex|gemini` tries one with a made-up entry.
- **Grok** looks things up on the web: click Grok in the hall, or say "ask Grok …". He is on the Free plan, so he is used sparingly: a fresh session in an empty folder outside this one, only the question and three lines of instructions, at most 4 steps, no retries, never for tests or in the background. The same question again gets the answer from before (`grok_reuse_hours`; a day for entries) unless you ask for the latest. When his free week is full, Gemini looks it up and says so. His card shows what is used, what is left and when it starts again. The answer becomes a Research entry with its links; what rests on a post on X is marked unverified, and a link that wasn't among the search results is marked too. Grok may keep what it is sent, so it never gets drone or CAD work, code, money or keys. A general question ("best motors for a 25 kg VTOL") may go; one that holds a name, a sentence or an exact figure of your own designs is refused (`router/own_design.py`), and so is every question while your entries can't be read. Its sandbox does nothing on Windows: what counts is that it is given its search and no other tool. `MERLIN_DRONE_WORDS` in `.env` adds names that must never go out. `python tools/ask_grok.py "…"` asks from a terminal.
- **Graphics card**: a solver, a game or a full-screen 3D program takes the card. The local models are unloaded, their work waits, and it goes on two minutes after you close the game. **Pause local models** (dashboard; in the hall under Merlin's bell) or `merlin gpu pause` does it by hand, until you switch it back. Programs that are taken for a game by mistake go in `not_games`. Otherwise Merlin's ears, voice and model are loaded when M.E.R.L.I.N. starts and stay loaded (`briefing/warm.py`); the model also leaves when less than 1.2 GB of memory is free. The hub uses the same loaded model (`backend/local_model.py`).
- **Qwen** may do nothing until its test is passed (`tools/qwen_test.py`, then `approved_for` in `config/merlin.toml`). Its audits are called "Local light check" and are never Verified.
- **Rules for agents**: write them in `AGENTS.md`; `python tools/sync_agents.py` copies them to `CLAUDE.md` and `GEMINI.md`. All three stay out of Git.
- **Back to the old routing**: put `MERLIN_ROUTING=v1` in `.env` and run `docker compose up -d backend`. The hub then works without the router and without its check; export control still holds. The month's spending is kept in both.
- Tests: `python -m venv .venv`, `.venv\Scripts\pip install pytest`, then `.venv\Scripts\python -m pytest`. `-m integration` asks the real Qwen. `python tools/scan_commits.py main..HEAD` looks for secrets in commits.
- A new source for the briefing is a `Source` in `briefing/sources/__init__.py`: a name, how often, which hosts, a function that returns its items, and whether they are private.

## Desktop icon (Windows)

`powershell -ExecutionPolicy Bypass -File tools\launcher\install.ps1` puts two icons on the desktop. If the hall's page crashes, the briefing program writes the error and the memory of the last minutes to `%LOCALAPPDATA%\MERLIN\hall-crashes.jsonl` and opens the hall again, once (`local/briefenv/Scripts/pip install psutil`).

- **M.E.R.L.I.N** starts what is not running yet (the router, Docker Desktop, the database and backend, the hall's production build, God's Eye View, the briefing, the dashboard, and the gateway and tunnel once `CLOUDFLARE_TUNNEL_TOKEN` is set) and opens the hall in an Edge window with a profile of its own. On mains power that window uses the fast graphics chip, on battery the frugal one; this is decided when it opens.
- **Stop M.E.R.L.I.N** closes the window and stops all of it, the tunnel included. Entries are kept and Docker Desktop stays open.
- With `MERLIN_MCP_HOST` set (the tunnel's public host name), the hall knocks at that address every two minutes, without a token, and says **Connector offline** when nobody can get through. Double-click the icon again to start what is missing.
- God's Eye View is looked for in `../gods-eye-view`, or in `MERLIN_GODS_EYE_DIR` from `.env`. Without it the hall opens all the same.
- After an update the hall is built once, which takes about a minute. Logs are in `%LOCALAPPDATA%\MERLIN`.

## The hall

- `/hall?rehearse` (or `?rehearse=GEMINI`) plays the arrival of a letter; `&letters=3` sends several in a row. `&audit=40` makes the audit last 40 seconds: while Merlin reads, everyone at the table works, each with their own tools. Nothing is saved.
- Two boards behind the council show the newest results and what needs you. The Great Board on the back wall holds simulations, trends, calculations and whatever you move there. Click a board, or any entry, and the viewer goes to it; Esc goes back. An entry opens with a short summary and what you need to do; the original text is folded away underneath. While nobody reads it, the Great Board shows a chart of the northern sky.
- Archive and Delete burn the entry's scroll at once and offer Undo for eight seconds (Ctrl+Z works too). Nothing asks for confirmation except deleting for good, on the dashboard.
- The far end is Merlin's workshop. Its light is worked out in its own paint (`pools.ts`), not by lamps, so it costs little.
- Open the orb for the topics and their entries, or search all of them.
- The feather button opens light mode: only the orb, seen from inside, with nothing of the 3D hall loaded. Each topic that holds something is one branching neuron with a colour of its own, each entry a light on it, and gold ones need you. Point at a light for its name, click it to read it, type to light up what matches. "Needs you" lights those up and lists them. Talking, typing and requests work as in the hall: the orb shows when Merlin listens, thinks and talks, and its core follows his voice. It draws at most 30 pictures a second and none while nothing happens, while it is hidden or while you read. The hall changes to it by itself when memory stays above `MERLIN_LIGHT_AT` percent (97 unless set, 0 for never); the local model is sent out of memory first.
- Nothing plays in the background. The hall and the vault only have short effects (a door, a click, a chime), made by the page itself (`components/hall/sound.ts`): under a second, soft, and never while you talk. The loudspeaker button turns them and the voices off. Light mode has none.
- The note button lets the orb move to the music this computer plays, from any app. The briefing program measures it: `local/briefenv/Scripts/pip install soundcard numpy`. Only three loudness numbers reach the hall; no sound is saved, the microphone is not used, and nothing listens while the switch is off or the hall is hidden.
- An aircraft on the table: set `MERLIN_CAD` in `.env` to a pattern such as `C:\path\to\cad\**\*.step`, make an environment with `python -m venv local/cadenv` and `local/cadenv/Scripts/pip install -r tools/drone/requirements.txt`, then run `local/cadenv/Scripts/python tools/drone/update.py`. It takes the newest file, splits it into parts and keeps the result in `local/`, which Git ignores.
- The raven, the scroll shelf, the hearth, the cat and the torch plates are made by `blender -b -P tools/blender/characters.py -- <folder for previews> raven nook hearth cat plaque workshop`. The workshop's furniture is in `tools/blender/workshop.py`.
- After changing the hall's lighting or materials, `tools/blender/` bakes them again; `/hall?probe` saves the picture that metal reflects (`pack_textures.py --probe`). Stone and wood are `.ktx2` files, made with `tools/blender/textures_ktx2.mjs`.

## Topics

`frontend/public/topics.json` lists what an entry can be about. Every new entry is stored first and then read by the local model (`LOCAL_VISION_MODEL` in Ollama), which files it under one of them. If Ollama is not running, keywords decide and the model catches up later.

- To change the list, edit the file and run `docker compose up -d --force-recreate backend frontend`. `covers` is what the model reads; `words` are only for the keywords. The last topic takes whatever fits none of the others.
- When you rename a topic, add the old name under `older_names`: entries move over and are sorted again.
- A wrong one can be corrected on the dashboard, next to the entry's title. `MERLIN_LOCAL_SORT=false` turns the model off.

## Ratings, previews and optional details

- The local model rates each new entry as **needs you**, **result** or **noise** and writes a short title and one or two plain sentences. Noise and tests stay out of the hall and are found by searching. Correct a rating with one click; the model learns from your corrections. **Needs you** is hard to earn: the model must name what is open (a choice, an approval, money, an account, or a fault that customers see) and quote the words that say so. Code checks both, and a later entry that settles it, or work that simply went on, takes it off the board. Every rating shows its reason.
- An entry may also carry `confidence`, `assumptions`, `next_steps`, `series` (data for a trendline), `equations` and `cfd`. All are optional. The hub works out fits, results and differences itself (`backend/details.py`); what was not sent is shown as "not provided", and a simulation without a real test as "unvalidated".
- After changing `backend/details.py`, copy its schema to the local server: `docker compose exec -T backend python -c "import json,details; print(json.dumps(details.schema(), indent=1))" > mcp_server/details.schema.json`.

## Writing back

**Write reply** on an entry, in the hall and on the dashboard, drafts a message to the agent that sent it. The draft is put together from the entry (title, ID, what it asks of you, why, and the figures that go with it); no model writes it.

- **Draft**: edit it as you like. It stays in that browser, so the hall and the dashboard each keep their own and no agent can see it. **Cancel** throws it away.
- **Approved**: it is saved in the database, copied to the clipboard, and **Open ChatGPT** (or the sender's own app) appears. Approving is only possible from the two pages, not for programs or agents.
- **Picked up**: the agent fetched it with `get_pending_replies` and confirmed it with `ack_reply`. Each agent gets only its own replies, by the token it logs in with; Claude Code, Codex and Claude Desktop have the same two tools in the local connector.

An agent looks for replies when you ask it to; nothing is pushed into its chat. An entry in the trash holds its replies back, and deleting it for good deletes them. Senders can be answered once they have an `app` address in `agents.json`.

## Deleting

Only on the dashboard, never through a connector. Deleted entries leave the hall, the charts and the comparisons at once and stay in the trash for 30 days, where they can be restored or deleted for good.

## The briefing

`briefing/` is a small program on this computer only. It reads public sources, your entries and this computer's health on a schedule, writes a morning brief and answers questions. The desktop icon starts it; the sunrise button in the hall opens it on the board. It never sends, changes, deletes or runs anything, and the tunnel can't reach it.

- Settings are in `local/briefing.json`, which Git ignores; `briefing/config.py` lists them all. A start: `{"home": [41.59, -93.62], "state": "IA", "brief_at": "07:00", "interests": "drones, aerospace", "deadlines": [{"what": "Internship application", "date": "2027-01-31", "url": "https://..."}]}`. `home` is for buses and trails; at the first start it moves into the encrypted vault and leaves this file. Weather and local news follow where you are.
- `brain.use` picks who writes: `gemma` (in Ollama, woken only when 4 GB are free), `server` (any server with the OpenAI chat format, such as your own on another computer), `antigravity` (the unmodified CLI, after `python -m briefing check-brain` has passed) or `none`. Entries and other private notes go only to a model on your own computers unless `private_to_cloud` is true.
- Talking instead of typing: `python -m venv local/briefenv`, then `local/briefenv/Scripts/pip install faster-whisper`. The microphone is on only while the button is held, and the sound stays on this computer.
- `python -m briefing now` reads every source and says how it went. Tests: `python -m unittest briefing.tests.test_briefing`.

## The vault: your money

The steel door with the brass wheel, in the arch on the right wall, opens the vault. It shows balances, card debt, bills, subscriptions, every transaction, and reports by day, week and month. It only reads: the program has no way to ask Plaid for a transfer, and no trading.

Behind the door is a round room. Every chart hangs on one curved wall: click a piece to go up to it and see the details, and Escape to step back. A banker keeps the ledger behind the counter, points at what you open, and says which bill is due or which bank needs a new sign-in, never an amount. **Hide amounts** covers every figure, and the room is locked and cleared when you leave. If it can't be drawn, the same figures open as a plain page.

- **Keys** go into the vault's Settings, never into a file or a chat: the Plaid client ID with its Sandbox and Production secrets, and free Finnhub and Tiingo keys. Practice (Sandbox) and real accounts are kept in separate files.
- **Connecting** happens in a window of its own, with nothing else in it. A Plaid Trial has ten real connections and removing one doesn't give it back, so a broken one is repaired, and accounts that are already connected are recognised before one is used up.
- **Where it is kept**: `local/vault/`, encrypted with a key that Windows ties to your account. `python -m briefing backup` copies it, still encrypted, and proves the copy by restoring it into a temporary folder and comparing every row; M.E.R.L.I.N can keep running. With `backup_password` (a file) and `vault_copies` (folders) in `local/briefing.json`, encrypted copies go into your backups; on a new computer, put that copy in `local/vault/` and run `python -m briefing recover`.
- **Who can read it**: only the hall's own page on this computer. The dashboard, other sites, the tunnel, the connector and containers are refused. "Check now" in Settings tries all of these from the public address, and a real account can only be connected right after that passes. A program you run yourself on this computer could still pretend to be the hall.
- **Figures** are worked out in code (`briefing/sums.py`). Transfers and card payments are not spending, and a pending charge is replaced by the posted one. Money that went to or came from a connected broker is recognised by the broker's own list, whatever the bank calls it. A Roth IRA or other retirement account counts in net worth and has its own view under Stocks; its gains, dividends and weights never mix with regular investing. Gemma may write a sentence about them on this computer; one with a figure she wasn't given is thrown away. Correct a category once and it is remembered.
- **Stocks** (`briefing/stocks.py`): what the broker shares, at Finnhub's live prices, with Tiingo's daily history for charts, averages, highs and lows, volatility and falls, against the S&P 500 (the fund SPY). Only ticker symbols go out, and never the day you bought. Holdings are checked against the broker's own total, and what is missing is listed. Your portfolio's line follows the shares, so money you put in is not a gain. Facts and past prices only.

It needs `pip install cryptography` in `local/briefenv`. Tests: `python -m unittest briefing.tests.test_private briefing.tests.test_stocks`. The boards themselves are opened with made-up gaps by `npm test` in `frontend/`. A value that is missing reads "not available", never 0, and a board that breaks says so and offers Retry while the rest goes on.

## Talking to Merlin and the banker

While the hall is open it listens for a name: "Merlin", "Banker", or Claude, ChatGPT, Codex, Gemini or Grok, whose latest entry is then told. What holds no name is dropped, and for about eight seconds after an answer you can go on without one. Say his name or "stop" while he speaks and he stops; other words count again once he is silent, so that he never takes himself for you. The button at the bottom left, or the space bar, still works: hold, speak, let go. Its light is red while he hears you, amber while he thinks and blue while he speaks; the button beside it mutes the microphone. When an answer takes longer he says "One moment, Sir" first. Merlin answers in the hall, the banker in the vault or when you say "ask the banker". Escape or "stop" silences them. The words stay hidden unless you switch on **Captions** under the gear, the sound fails, or there is a link to open.

- **What they can do** is a fixed list (`briefing/talk.py`): what needs you, read or open an entry, calendar, weather, stocks, spending, bills and debts, the news, explain an article, save it for later, open the vault or a board, stop. Code matches the words first; the model may only sort what is left into the same list. They can't delete, send, buy or change a setting, and say so. The last ten minutes are kept in memory for "that article", "go on" and "the second one", and are gone after that, when the computer is locked and at a restart.
- **General questions** (`briefing/general.py`, `backend/world.py`): films, history, science, advice or a chat. Your own things come first; an unclear question is checked against your entries, and if nothing fits it is just answered. Advice, jokes and chat are answered by the model on this computer, and so are capitals and famous dates, but only when its answer agrees with the list in `briefing/known.py`. Everything else, and anything technical, medical, legal or about money, goes to Google's fast model on the free key (`router/quick.py`, `[quick]` in `config/merlin.toml`): he starts speaking at its first full sentence, and a second model is asked when the first is silent for a second. Your Gemini plan is the backup. `[free_key]` keeps the last of the key's requests a day (`kept_for_spoken`) for your spoken questions: audits then wait for the next day. When a limit is in the way he says which one and until when: "Google's limit is reached", "the hub's safety limit is reached" (the careful line below it) or "Grok's free limit is reached", and the next one that may see the question answers. Gemini's card in the hall shows the key's day, which is the hub's own careful limit, and your plan as Google itself counts it. Recent things are searched live by Gemini, and by Grok only when Gemini can't answer; the page is shown. Never Claude, ChatGPT or the paid key. Only the question leaves, and with "go deeper" the general answers you have already heard on that topic, after the comparison with your own designs and the DLP check; one that may not leave is answered here or not at all, and he says so. He remembers the last few questions, and what he doesn't know he says. "Go deeper", "tell me more", "keep going" or "expand on that" goes on where he stopped: first the why or how, then the backstory, then a detail that few people know. A sentence that mostly repeats what he said is skipped (`briefing/further.py`), and when nothing solid is left he says so and offers something related. It thinks longer than an ordinary answer (`[deeper]` in `config/merlin.toml`), so the next level is fetched while he tells this one. On your own entries only the model on this computer does it. `python tools/go_deeper.py` tries it. `python tools/twenty_questions.py` asks twenty and shows who answered and when the answer itself could be heard. It keeps what came from outside in `local/test-answers.json` and plays it again, and tests never use more than half of a plan or of the free key's day (`[tests]`), aren't counted as yours, and never ask Grok.
- **Explaining an article**: `backend/public_page.py` fetches the original (public addresses only, 2 MB, 10 seconds, no cookies), and the model on this computer says what happened, why it matters and what is unclear. A sentence with a number or name that isn't in the article is thrown away. An article that doesn't load, or stands behind a paywall, is never guessed from its headline.
- **Think harder** sends that one public article and the words of your question to Gemini through the hub, at most five times a day (`MERLIN_EXPERT_PER_DAY`), inside the daily limits. News from nearby, headlines about your stocks and questions that hold anything private are refused.
- **During a simulation** (Fluent, CFX, OpenFOAM and others) no language model is loaded unless the graphics card has room for it. Everything that code answers goes on.
- **Settings**: the small gear beside the talk button. What stays on this computer (**Export controlled**), and the voices: Microphone and speaker by their real names, a live level, sensitivity, the talk key, volume and speed for each voice, the word "Merlin", and a five-second microphone test whose recording is deleted. The name of the microphone in use is shown while you talk; one that is unplugged, blocked or silent says so.
- **Subscriptions and bills**: worked out on this computer from the payments the bank has already sent (`briefing/repeats.py`), weekly to yearly. Three payments are "Confirmed", two "Likely", one to a well-known service "Possible". Groceries, gas, restaurants, transfers and cash never count; rent, phone, insurance, loans and utilities stand under Bills. Confirm, rename or dismiss one and it is remembered.
- **Hearing**: with captions on, click the words to correct a mistake and ask again. Whisper large-v3-turbo is used while it fits on the graphics card, and is loaded first at the start when there is room for it and the language model; else Parakeet when it is installed, otherwise the small Whisper. More words he should know can stand in `local/briefing/speech/words.txt`, one per line. Your own tickers, accounts, projects and appointments help the speech model (`briefing/names.py`, needs `pip install wordfreq`); an ordinary word is never changed, and if it only sounds like a name he asks "Did you say…?". Under the gear, or at http://localhost:3100/hall/voice, you can read fifteen sentences and test the speech models on your own voice, the way the hall hears it: put Parakeet TDT v2 (`istupakov/parakeet-tdt-0.6b-v2-onnx`, int8, needs `pip install onnx-asr`) in `local/briefing/speech/parakeet` and Whisper large-v3-turbo (`mobiuslabsgmbh/faster-whisper-large-v3-turbo`) in `local/briefing/speech/turbo`. Your own sentences can stand beside the seven fixed ones in `local/briefing/ears-test/sentences.json`.
- **How they talk**: Merlin is a calm butler, the banker is more formal and old-fashioned. There is one manner each and no setting for it; their voices are chosen under the bell and in the vault's ledger. The lines are in `briefing/manner.py`, and their mood follows the numbers, without deposits and against the S&P 500. Debts and missed bills are always said calmly. Amounts are only spoken when you ask "how much".
- **One way in**: the hall, the talk button, the settings and the recorder open the microphone with the same function (`frontend/components/hall/ears.ts`). It is opened plain, and the part that listens has no loudspeaker of its own, or it would lose sound whenever the loudspeaker stutters. The browser's echo canceller, noise reduction and automatic volume are only switched on beside it while Merlin speaks or one of the hall's short effects sounds, because they can swallow whole words of yours. At any other time what you say reaches the speech model as the microphone gave it. What is said over his voice is read twice, with and without his echo, and the surer version counts unless words are missing in it; your "Merlin" and "stop" are looked for in both. His own words are taken out by their order, and only what was said while he spoke can be his.
- **Last heard** (off; under the gear, or at http://localhost:3100/hall/heard): the last ten things he took as meant for him, with the recording, the words, the model and the time (`briefing/heard.py`). They stay in `local/briefing/last-heard`, are deleted after 24 hours, with one button, and when you turn it off. What was said without a name is never kept.
- **Listen for a name** (on; the switch is under the gear): a small model on this computer finds speech in the sound (`briefing/always.py`), and only what it finds is read. He keeps about 0.6 seconds from before your first word, waits for a pause (0.8 seconds after a finished sentence, longer when it may go on or was only his name) and reads the whole sentence at once. It pauses during a game, when muted, when the computer is locked and when the hall is hidden. One window listens at a time.

Everything is said and understood on this computer: Kokoro-82M speaks (`briefing/voice.py`), Parakeet or Whisper listens (`briefing/ears.py`), and neither sound nor words are kept, unless you turn on “Last heard”. Before anything is spoken, numbers, units, dates and money are turned into words (`briefing/units.py`, `briefing/aloud.py`): "60 Nm" is "sixty newton meters", "12.76 kg" is "about twelve point eight kilos", and the page keeps the exact value.

It needs `pip install kokoro-onnx faster-whisper` in `local/briefenv`, and `kokoro-v1.0.onnx` with `voices-v1.0.bin` (from the releases of thewh1teagle/kokoro-onnx) in `local/briefing/voice`. Without them the hall stays silent. Tests: `python -m unittest briefing.tests.test_talk`. `python tools/hall_ears.py named` (with `local/briefenv`) plays your recordings into the real hall page as its microphone and counts the wrong words; its other scenes have him talk over you, keep the page busy, or begin right after a start. Add `--loud`: with the hall muted some faults don't show. `--room` listens with the real microphone, so only use it when nobody else is there.

An open entry has **Read aloud**, and the orb pulses with the voice. Dates, times, years and money are put into words first (`briefing/aloud.py`), so December 22 is "December the twenty-second".

## Place, weather, news, calendar and the daily briefing

The first time the hall opens on a day, Merlin gives a briefing of under 45 seconds: weather, the next appointment, what needs you, one money headline without amounts, the stock that moved most, and one or two headlines. Code writes it (`briefing/spoken.py`), no model. A headline is given beside a stock only when it names the company and says the same direction. A source that is down is named. The bell has **Brief me** to hear it again, and **Read the amounts aloud**.

- **Place** comes from Windows' location service when the hall opens, when the network changes and every 30 minutes; else from your internet address, marked approximate; or from a city you choose. Only the present place is kept, rounded to about a kilometre and encrypted.
- **Weather** is from the National Weather Service, and from Open-Meteo outside the United States, where warnings aren't covered. **News** is Google News' RSS for your area and your topics, under 24 hours old, with the outlet's name.
- **Calendar**: paste Google Calendar's secret iCal address in the vault's Settings. It is only read, and Google can take hours to pass on a change.
- All of this, with the briefing's cache, is encrypted in `local/vault/`, answered only to the hall, and shown to no model that isn't on this computer. While M.E.R.L.I.N runs, `python -m briefing now`, `brief` and `ask` leave it to the hall.

It needs `pip install icalendar recurring-ical-events` in `local/briefenv`. Tests: `python -m unittest briefing.tests.test_near briefing.tests.test_voice`.

## Backing up the database

`python tools/database.py backup` copies it to `local/backups` and proves the copy by restoring it into a throwaway database and comparing every row. `restore <file> --yes` puts a copy back, after backing up the present one. Both work wherever Docker does.

## Adding an agent

`frontend/public/agents.json` is the one list of who your agents are. Both pages, the backend and the local tools read it.

1. Add a line: `{ "id": "NEWBIE", "name": "Newbie", "color": "#66ccff", "model": "guest", "access": "submit" }`
   - `model`: `guest`, the blank hooded figure in the agent's color; `none` keeps the agent out of the hall. For a character of its own, see below.
   - `chair` (optional): 0 to 5, from your left. Chairs 0 and 1, 2 and 3, 4 and 5 stand together. Without one the agent stands between the chairs.
   - `place`: `table` (optional) makes the model an object on the table instead of a member, as GitHub's ledger is.
   - `access`: `full` (submit and read), `submit` (submit only), `read` (read only) or `local` (no token; it submits from this computer).
   - `app` (optional): the https address where you go on talking with it. With one, its entries get **Write reply**.
   - `unverified` (optional): a warning every entry of this agent carries. The auditor can then never mark one as verified. Grok has it, because it reads posts on X.
   - `raven` (optional): its entries come by raven instead of through the door, and the agent reads them before they go to the orb.
2. Unless it is `local`, give it a token: `python tools/agents.py rotate NEWBIE`
3. `docker compose --profile tunnel up -d --force-recreate backend frontend mcp-gateway`, then `python tools/agents.py copy NEWBIE` puts its connector URL on the clipboard.

`python tools/agents.py check` shows whether every remote agent has its own token. Nothing here ever prints one.

## Making a character

Every agent starts as the same blank figure, so that everyone can make their own. Put `<agent id in small letters>.glb` in `frontend/public/models/mine/` and reload the page. That folder is ignored by Git. `gemma.glb` is Gemma, who writes the boards. `banker.glb` is the banker in the vault. To let him write, weigh and point he needs one skinned mesh with these bones, looking along +z and standing on the floor: `Root`, `Hips`, `Waist`, `Chest`, `Neck`, `Head`; on each side (`L` is −x, `R` is +x) `Clav`, `Delt`, `Arm`, `ArmT`, `Elbow`, `Fore`, `ForeA`, `ForeB`, `Wrist`, `Hand`, and `F00` to `F42` with half-way bones `H00` to `H42` for the fingers; and `Keys`, `ChainL`, `ChainR`, `Fob`. The extra property `hand` gives the fingertips and how thick the fingers are. See `figure.ts`. Any other model stands there and nods.

- Shape: metres, facing +Z, origin on the floor under the chair. The seat is at 0.60, the table top at 0.80 with its edge at z = 0.55. Draco compression is fine; keep it under about 100,000 triangles.
- Named parts, each with its origin at the joint. `Body` is required. `Head`, `Eyes`, `ArmL` and `ArmR` move if they are there. A full figure adds `Chest`, `Mark`, `ForeL`, `ForeR`, `HandL` and `HandR`, and may hold a `Scythe`, `Staff` or `Flag`. A hand whose object carries `fingers` (the joints of each finger) can move and grip; `joints()` in `tools/blender/characters.py` writes them. Without it the hand stays stiff.
- Materials named `tint`, `tinttrim` and `tintglow` take the agent's color.
- `<same name>.json` (optional): `move`, what it does all day and when clicked (`nod`; `hops`, reads a book; `hammer`, works at an anvil; `typing`, a keyboard and screen of light; `scythe`, an hourglass; `staff`, a map of stars; `float`, stays seated, taps the helmet, lights up a star map and salutes), `height` of the name in metres, `rim` light for dark cloth (0 to 0.4), `accent` and `rainbow` for the mark.
- With Blender: `guest()` in `tools/blender/characters.py` is the example. Write your own functions in `local/characters.py`, list their names in `OWN`, and run `blender -b -P tools/blender/characters.py -- <folder for previews> <name>`.

## Remote agents (MCP through the tunnel)

The backend serves stateless Streamable HTTP MCP at `POST /mcp` (JSON responses; `GET` returns 405; no SSE or stdio needed).
It is exposed only through the `mcp-gateway` + `tunnel` containers, which forward nothing except `POST /mcp...` and the one-time upload links, and rate-limit both.

- Each agent has its own token, `MERLIN_MCP_<ID>_TOKEN` in `.env.agents` (git-ignored, read by the gateway only). Its URL is `https://<tunnel-host>/mcp/<token>`, or `POST /mcp` with `Authorization: Bearer <token>`.
- The token decides who an entry is credited to; what a caller says about itself is ignored. `access` in `agents.json` decides which tools it sees.
- Every agent with a token also has `get_pending_replies` and `ack_reply` for its own mail (see **Writing back**).
- Reading means `list_submissions`, `get_submission`, `get_latest_handoff` and `ack_handoff` (which only appends an acknowledgement).
- To replace tokens: `python tools/agents.py rotate --all` (or name the agents), then recreate the gateway. The old ones stop working at once.
- `docker compose logs backend` shows which agent called which tool, as `[mcp] GROK tools/call 'submit_to_merlin'`.

None of the tools can start an LLM audit. Only `get_file` hands out a file; the other answers contain hashes, sizes and URIs.
The tunnel is a named Cloudflare tunnel: `docker compose --profile tunnel up -d` (token in `CLOUDFLARE_TUNNEL_TOKEN`; its public hostname must point at `http://mcp-gateway:8080`).
For a throwaway ngrok URL instead: `ngrok http 8080` (needs the gateway port published), then use `https://<ngrok-host>/mcp/<token>`.

### Files between your AIs

Any file one of them sends can be opened by the others. The sign-in of the connector is all it takes: no approval, no export question, no Windows Hello.

| Tool | Does |
|---|---|
| `find_files` | searches file names, types, entry titles and senders, newest first: "the latest pitch hub STEP" is enough |
| `list_files` | all files of one entry |
| `get_file` | one file, with its name, size and SHA-256. Text and images come in the answer; anything else as a link that works for 60 minutes (`MERLIN_DOWNLOAD_LINK_MINUTES`). ChatGPT also gets files up to 7 MB inside the answer. `as: "piece"` gives any file in pieces, for a chat that can't open links |
| `attach_files` | ChatGPT only: hands over files from the chat. `submit_to_merlin` takes them too, as `attachments` |

- Claude Code and Codex have the first three as well. `get_file` there saves to `Downloads/MERLIN/<entry>`, never replaces a file, and keeps nothing whose SHA-256 is wrong.
- **Files missing**: when an entry names a file that isn't attached, it is saved all the same. The sender is told at once what is missing and how to add it, and the entry shows "Files missing" in the hall until the files are there. A file that another entry or a ZIP holds isn't missing; of a ZIP only the list of names is read. Claude adds files with `request_upload`, ChatGPT with `attach_files`, Claude Code and Codex with an `attach_files` of their own that takes paths.
- **In the hall**: drag files anywhere onto it. With an entry open they are added to it, otherwise they become a new one. Every file on an entry has a Download button.
- Every type is taken and keeps its name. Nothing is ever run or shown as a page. A file that changed on the disk since it arrived is refused.
- A link is signed, holds for one file and stops working when the entry is deleted or switched to export controlled. Who has the link can download the file until it runs out.
- The hub fetches ChatGPT's files only from OpenAI's own storage.
- After an update of the tools, refresh the connector in Claude and ChatGPT: they keep the old list until then.

The code is `backend/stored.py`, `backend/missing.py`, `backend/chatgpt_files.py` and the file tools in `backend/mcp_tools.py`.

### Large files

`submit_to_merlin` takes files up to 1 MB inside the call. For anything bigger an agent submits its entry first and then calls `request_upload(submission_id, file_name, size_bytes, sha256)`. It gets back a one-time link for that one file, `https://<tunnel-host>/upload/<token>`:

1. Send the file in order, in chunks of 50 MB or less: `PUT <link>?offset=<bytes already sent>` with the chunk as the body. Each goes straight to the disk.
2. If the connection drops, `GET <link>` says how much arrived; go on from there.
3. After the last byte the size and the SHA-256 are compared with what was announced. If they match, the file is on the entry. If not, it is deleted and the answer says so.

A link ends after 30 minutes without a chunk, and what had arrived is deleted. An agent can attach only to entries it submitted itself, and may have 10 links open. Every type is allowed. Nothing is unpacked or run, and the files are left out of the audit. The entry shows each with its size and a download button.

Settings in `.env`: `MERLIN_UPLOAD_MAX_GB` (1), `MERLIN_UPLOAD_KEEP_FREE_GB` (20; refused if less would stay free), `MERLIN_UPLOAD_TOTAL_GB` (25; all stored files together, the trash and hand-offs too) and `MERLIN_UPLOAD_LINK_MINUTES` (30). The last two limits hold for every file, also those sent along with an entry and what a ZIP unpacks to. The code is `backend/big_files.py` and `backend/room.py`.

Register a hand-off whose files live elsewhere (local only, needs `X-Merlin-Secret`; for files on this PC use **Publishing hand-offs** below):
`curl -X POST localhost:8000/api/handoffs -H "X-Merlin-Secret: $MERLIN_INGEST_SECRET" -H "Content-Type: application/json" -d '{"division":"ENGINEERING","title":"...","commit_sha":"<sha>","manifest_sha256":"<64 hex>","artifacts":[{"name":"a.step","sha256":"<64 hex>","size_bytes":1,"uri":"/uploads/..."}]}'`

Check from a terminal: `curl -X POST <url> -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`

## Publishing hand-offs (STEP files, raw scripts, iterations)

Each iteration is one folder, `handoffs/<revision>/<run_id>/`. Publishing hashes every file, writes `manifest.json`
(filename, size, sha256, uri, iteration_id, raw_script_path) and makes it the active hand-off for its division.

**From an exported folder or ZIP** (copies it in, fills in the git commit, publishes):
```powershell
python connectors/publish_handoff.py --source C:\path\to\exports\bracket_rev_a.zip --revision REV-A --run run-01 --division ENGINEERING --title "Bracket Rev A" --script bracket.step=scripts/bracket.py
```

**Drop zone**: copy or sync files into `handoffs/<revision>/<run_id>/` and add `handoff.json` last, or drop
`handoffs/<revision>/<run_id>.zip` containing one. The backend publishes it once the folder stops changing, and writes the
outcome to `_status.json`. Minimum `handoff.json`:
```json
{"division": "ENGINEERING", "title": "Bracket Rev A", "commit_sha": "<git commit>", "files": ["bracket.step", "scripts/bracket.py"]}
```
- List every expected file in `files`; if one is missing, empty, or has a different `sha256`, nothing is published.
- A file kept in a GitHub release or LFS is listed with an `https` `uri`, `sha256` and `size_bytes`. It is recorded, not downloaded.
- A published run is final. Changed files under the same run ID are refused (409); use a new run ID. Earlier runs stay listed.
- An agent's own `manifest.json` is kept in the bundle as `source_manifest.json`.
- `raw_script_path` comes from `handoff.json`, else the script with the same name, else the bundle's only script, else `null`.

| Endpoint | Does |
|---|---|
| `POST /api/handoffs/publish` `{"revision","run_id"}` | publish a run folder (needs `X-Merlin-Secret`) |
| `GET /api/handoffs?division=ENGINEERING` | all iterations, newest first |
| `GET /api/handoffs/{id}/verify` | re-hash the files and manifest |
| `PATCH /api/handoffs/{id}` `{"is_active": true}` | go back to an earlier hand-off, or withdraw with `false` (needs `X-Merlin-Secret`) |

ChatGPT sends STEP files as `attachments` (see **Files between your AIs**) and raw scripts in the `files` field of `submit_to_merlin`.
A hand-off itself is still published from this PC.
