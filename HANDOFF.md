# M.E.R.L.I.N. hand-off

Updated 2026-12-31. This file is public, like the whole repo. On the owner's computer, read `local/HANDOFF-private.md` next: private notes, open security findings and the history. How everything works is in `README.md`.

- **Branch**: `phase0`, pushed, not merged, no pull request. `main` is older. Merge only when the owner asks.
- **State**: everything below runs on the owner's computer since the restart of 2026-12-31, 15:39.

## Done
- **Router** (`router/`, port 8790): checks everything before it leaves this computer, keeps count of each plan, and gives the graphics card to games first.
- **Plans** (`router/ask.py`): Claude, Codex, Gemini (`agy`) and Grok through their official programs. Everyday audits go to Gemini's plan first, then the free key. Second opinions only when a button is pressed. Grok does live research and never gets own designs, code, money or keys.
- **Voice**: the hall listens for a name while it is open, and he can be interrupted.
- **General questions**: `briefing/general.py` sorts them, `backend/world.py` holds the instructions, `router/quick.py` asks the free key, `Asker.spoken` and `Asker.general` in `router/ask.py` check and send.
  - Own data first. Advice, jokes, chat, capitals and famous dates: Gemma on this computer; code checks her capitals and dates against `briefing/known.py`. All other facts: `gemini-3.5-flash-lite` on the free key, streamed, spoken from the first full sentence on. Backup: Gemini's plan, then Gemma, and he says whose limit is in the way and until when. Recent things: a live search by Gemini, and Grok only when Gemini can't answer. Never Claude, ChatGPT or the paid key.
  - **"Go deeper" goes on instead of answering again** (also "tell me more", "keep going", "expand on that"). Before, it asked the same question for a longer answer and never said what had been told.
    - Every turn keeps `heard` (all he said on the topic) and `depth`. `WORLD.FURTHER` and `WORLD.LEVELS` ask for the why or how, then the backstory, then a little-known detail, and for `DONE: <related subject>` when nothing solid is left. He then says that in one sentence and offers it; "yes" takes it up.
    - `briefing/further.py` compares each sentence with what was heard, by its words, and drops it before it is spoken. No model, so no wait. It catches the same words, not the same thought in quite other words: that is left to the instructions.
    - More thought than ordinary answers (`[deeper]`), because without it the fast models got details wrong. The first "Go deeper" starts after 3 to 7 s; the next level is fetched meanwhile (`Talk.fetch_ahead`) and started after 0.1 s. That costs at most one unused request per topic.
    - Own entries and articles: `article.deeper` gives the model only the sentences not told yet; for an entry then older ones on the same subject. Entries only ever go to the model on this computer.
  - Only the question leaves, with "go deeper" also the general answers already heard on the topic (each checked like a question, and left out if it fails), and only after the comparison with own designs and the DLP check have both finished. They run side by side, and meanwhile the line to Google is opened with nothing sent on it.
  - The hub's own way for general questions (`/api/general`, `MERLIN_GENERAL_PER_DAY`) is gone.
  - Last full run of `tools/twenty_questions.py`, all new answers: 19 of 20 answered, the answer itself after 1.2 to 4.3 s, no wrong fact found. Before: up to 29.4 s. The live question was refused by the tests' own limit: Gemini's plan was above 80%, and one search by Grok can take more than half of its 5 hours. Asked by the owner it would go to Grok.

- **The job of 2026-12-24, late** (seven parts, each committed on its own):
  1. **Free Gemini key, done**: `[free_key]` counts every request of a Google day together (spoken, second model, audits, "think harder"). The last ones of a day are for spoken questions, and audits wait. `/usage` on the router, `/api/usage` on the hub, shown on Gemini's card by `components/hall/Allowance.tsx`.
  2. **Grok, done**: one run per question (`Asker._once`; changed on Dec 25, afternoon, see below), no retries (left alone, Grok repeats a failed request up to 15 times). A run without an answer counts too. Today's tokens are on his card. Not yet tried with the real Grok, because no test calls were wanted. The calls of Dec 24, 23:39 to 23:41 UTC did not come from M.E.R.L.I.N.: see the private notes, corrected on Dec 25.
  3. **Natural voice, done** (same voice): `briefing/units.py` and `words.py` turn every number and unit into words, rounded for the ear and by context ("60 nm" with a motor is newton meters); the screen keeps the exact value. `voice.pieces` cuts only after a sentence, at a comma or before a new clause, each voice has one steady loudness, and the hall hands the pieces to the sound card ahead of time (`voice.ts`). The instructions in `backend/world.py`, `general.py` and `manner.EAR` ask for connected sentences and what a number means. Eight threads instead of six make up for the longer first piece: first sound of a general answer 0.94 s instead of 0.83. Ten answers before and after are in `local/voice-samples/`.
  4. **Preload, done**: `briefing/warm.py` loads ears, voice and model when the icon starts M.E.R.L.I.N., tries each once and keeps them; about 20 s after the briefing starts he is ready, and the hall and the opening say "Ready". The card is given back for a solver, a game, the pause switch or less than 1.2 GB of free memory, and the model comes back by itself. The big find: the hub asked the same model with another context (4096 instead of 8192), or the smaller Gemma, and each time Ollama loaded anew for 12 s. `backend/local_model.py` now uses whichever is loaded, with the same context. The hall changes to light mode at 97 % of memory instead of 90.
  5. **Less load, done** (`tools/load.py`, rows in `local/measurements/load.jsonl`): the hall drew up to 165 pictures a second on a 165 Hz screen. Now at most 60, 30 after 8 s without a touch, 20 after three minutes, none when hidden: 59 % of the graphics chip before, 19 % after, half a minute after opening. The dashboard's container runs the finished pages instead of a development server: 858 MB before, 60 after; after a change it needs `docker compose up -d --build frontend`. The vault keeps its files, so going in again fetches nothing. Speech and hearing were on the processor already and stay there. Tried and left out: the voice without its memory arena (390 MB less, 40 % slower), the model file mapped into memory (no gain).
  6. **Nemotron 3.5 Bolt E4B, tested, not used**: the owner chose Gemma by ear, see the job of 2026-12-25, afternoon. The morning's job corrects the first count of wrong facts. With the instructions in use now: Gemma 0.46 s an answer and about 110 tokens a second, Nemotron 0.49 s and 73; 4.6 and 3.4 GB of the card. The file and a Modelfile are in `C:\models\nemotron-bolt`; `ollama create nemotron-bolt:e4b -f Modelfile` there takes 40 s, then set `brain.smart.model` in `local/briefing.json`. Answers: `local/nemotron-test/`.
  7. **Light mode, done**: see "Light mode as the approved mockup" below. `Mic` takes typed questions through its `typed` prop, and `loud.does` in `music.ts` tells the orb whether he listens, thinks or talks. `board.ts` was split: `slates.ts` holds what needs no 3D. The hall's own cursor is off there, because it had the page put together 165 times a second.

- **The job of 2026-12-25** (five parts):
  1. **Docker, done**: `~/.wslconfig` holds `memory=3GB` (there was none before; delete it and restart Docker to undo). The containers use about 0.3 GB without file cache, the whole Linux system 1.2 GB. After the restart all five run and every table of the database is the same as before. A full build of the dashboard's image passes under the cap. Docker's containers have no restart policy: after a restart of Docker by hand, start them with the icon.
  2. **What Grok saw on Dec 24**: private notes. No key has to be replaced.
  3. **Gemma against Nemotron, decided since: Gemma**: Gemma's "last race" answer, first counted as wrong, was right (a lucky guess: it can't know). With the old wording each model is wrong on the neutral point, and Nemotron also on whom Iron Man fights. The local instructions (`general.RULES`) make both of them choppy, 6 to 7 words a sentence. A new wording with examples (`talk4` in `local/dev/ear.py`) gives 14 words for Nemotron and 16 for Gemma, and hardly a sentence under 8. A list of joining words made Nemotron worse. It costs time: Gemma 0.62 s an answer, Nemotron 0.74. Wrong or crooked with it: Nemotron on the end of Iron Man and slightly on the neutral point, and it refused 1929 although it knew it; Gemma on why Canberra was chosen and on the order in which a bill is signed. Ten pairs of clips are in `local/voice-samples/gemma-or-nemotron/`, the key in a file of its own there. The new wording is in use since the afternoon.
  4. **Hall crash, done**: `briefing/hall_window.py` looks at the hall's Edge every 5 s (about 15 ms). When its page crashes, the exit code, the memory of the last five minutes and the card go into `%LOCALAPPDATA%\MERLIN\hall-crashes.jsonl`, and the launcher opens the hall again (`merlin.ps1 -Again`), once until the owner opens it anew. Errors inside the page (`app/hall/error.tsx`) and a lost picture report to `POST /crash` and count together with it. Tried with a separate Edge window that was made to crash, and with a page that fails on purpose; the launcher's `-Again` itself has not run yet, because the owner's hall was open.
  5. **Size of `phase0` against `main`** for a review: `git diff --shortstat main...phase0`. The review was not started.

- **The job of 2026-12-25, midday** (three parts):
  1. **Graphify, done**: `.graphifyignore` is in Git, `graphify-out/` stays out. The map is made without an AI model: `graphify extract . --code-only`. Use it with function names (`graphify explain _sent_topic`), not with sentences, and check the code: it knows neither web requests between programs nor conditions.
  2. **Topic names, done**: the topic of an entry may be called `domain` or `division`, through the local server, connected apps and the JSON way. The rule is `_sent_topic` in `backend/main.py`: division counts if both came; one that isn't a topic is logged as `[topics] WARNING`, and the entry is sorted as usual. Before, connected apps got no word that their `domain` was ignored, and a wrong `division` was refused. The entries this may have touched are listed in `local/topic-check-20261225.md`; none was moved.
  3. **Private limits, done**: the spending cap, the usage limits and the game folders are in `local/settings/merlin.toml`. `router/settings.py` puts them over `config/merlin.toml`, which now holds low examples that count when the private file is missing or broken. The hub asks the router for the money limits (`/limits`, `limits()` in `backend/spend.py`), because no container may see `local/`: `briefing/proof.py` checks that. Together the two files give exactly the settings of before. Tests use made-up limits. The most that can be approved for one audit is the month's cap from the same place (`api_run_audit` in `backend/main.py`), and the low one while the router hasn't said the owner's.

- **The job of 2026-12-25, afternoon** (four parts):
  1. **Model, done**: the owner chose B, which is Gemma (`gemma4:e4b`), the one already in use. The wording `talk4` is now `TALKS`, `RULES`, `SHORT` and `LONG` in `briefing/general.py`; the banker has a first line of his own, and one line forbids any statement about the owner's own things. Measured again: 0.63 s an answer, 17 words a sentence, the longer version 1.2 s. In the clips each model has two wrong facts, so B was not more factual. Way back: `ollama create nemotron-bolt:e4b -f Modelfile` in `C:\models\nemotron-bolt`, then `brain.smart.model` in `local/briefing.json`.
  2. **Gemini's plan, done**: the hub's own guess had blocked it, not Google. `router/meter.py` reads `agy usage --json` (about 3 s, asks no model): at the router's start, after each question, and when the last reading is older than ten minutes. With more than half left nobody waits for it. `[windows.gemini_cli]` is gone. Only `[plan_meter]` or a refusal by Google stops it; unreadable is "unknown" and it is asked all the same. Runs marked as a test (`usage_events.test`) aren't counted; Google's own percentage does include them.
  3. **Grok, done, tried only with made-up answers**: Gemini first for live questions. A fresh session in an empty folder outside the repo (`base.py` refuses one inside, `config.check` refuses `--continue`, `--resume` and the like), prompts under 700 letters, web search only (the Free plan refuses X search, and each try cost a step), 4 steps, no retries, never in a test. Answers are kept in the table `grok_answers` under a hash of the question, also over a restart. `grok usage` fills his card and the check before he is asked; if it can't be read, `[windows.grok_cli]` gives an estimate that is called one. When his week is full, `Asker.research` has Gemini look it up, and the entry is filed under Gemini.
  4. **Messages, done**: `Asker._limit` says whose limit it is and until when (`google`, `hub`, `grok`, or `busy` when a provider refuses although there is room), `manner.limits` puts it into words for Merlin and the banker, and the audit messages (`backend/quota.py`) and both cards say it the same way.
  - **Live test**, once, through Gemini: "Who won the last Formula One race?" was answered rightly after 16 s, with the page.

### What failed with the owner's real voice (2026-12-25, evening)
The earlier tests asked in a tidy order, with a clean memory, through `/hear`. The hall's microphone is always on and uses `/private/listen` (`briefing/always.py`), which no test had gone through.
- **Memory**: "the first movie" counted as going back to something, so Gemma reworded it with older topics; "Who plays him?" came back unchanged and was sent out like that. "Go deeper" was misheard. Now the last real answer is the topic (`Talk.topic`), whoever gave it; failed, unclear and in-between turns wipe nothing; a rewording that still says "him" is not taken; an answer like "I don't know what you're referring to" counts as none; without a topic he asks "About what, Sir?". A follow-up on the owner's own figures is answered from them and doesn't leave.
- **Hearing**: the only change had been base.en to Parakeet with 3 threads instead of 6. The threads change no word. The owner's ten clean recordings came out nearly right with either, starts included, and in a test browser the noise filter made no difference; noise, echo and a cut start did (Parakeet: 1 of 72 words wrong clean, 11 to 17 spoilt). What spoilt the two sentences of that evening isn't known, because no sound is kept. Two real faults were found: Parakeet can't be given hints, and the always-on path never asked "Did you say...?" (Parakeet's mean mark stays near 0 even when half the words are wrong, and the page threw the doubt away).
  Now Whisper large v3 turbo runs on the graphics card when 1.6 GB are free (it takes 1.0, `int8_float16`, with the CUDA files Ollama brings), after the language model, and leaves for a game or a solver; then Parakeet hears. Through the full listener, ten recordings, 72 words: Parakeet 7 wrong, 0.60 s; turbo 1 wrong, 0.63 s. Spoilt in five ways, 360 words: 57 and 42 wrong. Hints: `ears.WORDS`, topics, rooms, the owner's names, and one word per line in `local/briefing/speech/words.txt`. When the mark is low and the other model hears something else, he asks first.
- **Routing**: `world.steady` knows how-to and technical questions. They go to the free key with their own instructions (typical range, what it depends on, the manual), then to the Gemini plan, never to a live search or Grok. "Unsure" from the free key now asks the plan before he gives up.
- **Dates**: `known.py` holds the exact day where it is undisputed, and an answer with the year alone is no longer accepted. The free key is told to give the full date too.
- **Recorder**: http://localhost:3100/hall/voice, also under the gear. 15 sentences through the hall's own microphone and filters, saved in `local/briefing/ears-test`, one button to test them through the listener with every speech setup, one to delete them all. The hall doesn't listen while one is read.
- Checked with the real Gemma, the new router code and the real free key (as a test, never Grok), and with the page in a test browser. The owner's own recordings through the hall: see the next part.

### Why the open hall heard worse than the recorder (2026-12-25, night)
The recorder had 0 of 92 words wrong, the hall got the same sentence wrong minutes later. `tools/hall_ears.py` plays the owner's recordings into the real hall page as its microphone, with a briefing, a hub and a window of its own; `--room` uses the real loudspeakers and the real microphone.
- **The same in both**: Whisper turbo on the graphics card, 16 kHz, one channel, filters, volume, hints, 32 ms frames, the running code (built that afternoon).
- **What broke it**: the recorder page is silent, the hall is not. (1) Both opened the microphone with the browser's echo canceller. In the hall the fire (gone since Dec 26) and his voice gave it something to cancel, and it cut words of the owner's out. With the recordings as the browser's microphone and the old code: hall silent, 0 of 48 words wrong; hall audible, the first sentence after opening was lost in every run, and everything said over "Yes, Sir?". (2) `always.py` treated what was said over his voice, or up to half a second after it, as his own: such a question was cut at its beginning or thrown away, and a follow-up that used words he had just said ("Explain Iron Man, the first movie") was deleted as an echo. (3) A sentence was over after 0.38 s of quiet, and the next one lost what came before its first word. The recorder's own test fed the listener without his voice, so it could not see any of this. (4) The engine that cuts the microphone's sound into frames was tied to the loudspeaker. When the loudspeaker stutters on a busy computer, that engine's clock stops with it, and what the microphone hears meanwhile is lost without a trace: 4.7 of 97 s in one run, which made 37 of 92 words wrong. It comes and goes: the runs with the old code did not have it, and whether it was there at 4:08 PM can't be told any more. Measured side by side for 22 s: 1.17 s lost with a loudspeaker, whatever the latency setting, 0.00 s without one (`sinkId: none` in `ears.ts`).
- **Now**: one function opens the microphone for everything (`open` in `components/hall/ears.ts`), plain; the canceller is opened beside it only while he speaks (`brace`, `heard`) and closed 0.15 s after. What is said in those moments is read twice, with and without his echo, and the surer version counts, but never one in which words are missing that the other has and he didn't say (`lacks`). A canceller that was just opened can swallow all of the owner's words, so his name and "stop" are also looked for in the plain sound (`_over_him`); from then on that one is followed. `always.Listener` keeps 0.64 s from before the first word, waits 0.8 s (1.2 s when the sentence may go on, 1.7 s after his bare name) and hands over the whole sentence at once. Over his voice only his name, "stop" or a plain command counts; over Merlin's "Yes, Sir?" the question itself does, too (not over the banker's longer "At your service, Sir.", which passed for the owner in 2 of 20 tries; Merlin's in 0 of 20). His own words are found by their order, and what was said while he was silent can't be his.
- **Right after a start** Parakeet listened until the language model was loaded, and for another two minutes when the card was full at that moment (34 of 92 words wrong). `warm.py` now loads the large ears first when both fit, tries again every 20 s, and "Ready" waits for them.
- **Slow looks**: Whisper tried up to six times on noise or on his voice, each time up to its full length, which took up to 4.8 s while the hall was busy. Now two tries, no more text than can be said in that time, and text that only repeats itself doesn't count (`_whisper` in `ears.py`).
- **Last heard**: `briefing/heard.py`, `components/hall/Lately.tsx`, http://localhost:3100/hall/heard and under the gear. Off for anybody new; on for the owner.
- **Numbers** (15 recordings, 92 words, wrong words):

| Scene (the hall audible) | Old code | Now |
|---|---|---|
| His name first | 6 of 30 (part of the sentences) | 0 of 92 |
| His name, "Yes, Sir?", then the question | 27 of 27 (part) | 0 of 92 |
| While he talks | 6 of 27 (part) | 0 of 92, twice |
| The hall busy drawing | not measured | 0 of 92 |
| Right after a start | 34 of 92 (before `warm.py` changed) | 0 of 92 |
| "Stop", "Merlin" and "stop" again over his voice | not measured | 0 of 21, he stopped each time |
| "Explain Iron Man, the first movie", "Who plays him?", "Go deeper", real answers | not measured | 0 of 12, with his name and without it, and he stayed on it |

The recorder's own test after the change: 0 of 92. His voice alone, given to the listener at two levels, three texts: 0 mistakes in 11 runs of 24 to 28 s.
- **`--room` hears whoever is in the room.** So the tool asks for `--nobody-else-is-here` and never saves room sound. The same goes for the hall: for 8 s after an answer, and after "Yes, Sir?", he takes anybody's words for a question.
- **What `--room` can't show**: the canceller takes out everything the laptop plays, and there the recordings come out of the laptop's loudspeakers too. So the room run is right for his own voice, and for the owner's only while he is silent. How it is when the owner really talks over him from across the room is only known from the browser's fake microphone and from mixtures given to the listener. The fake microphone plays its file from the beginning for each opening, so the tool keeps the file in step.
- **Not proven**: the exact sound of 4:08 PM is gone, because nothing was kept then, so "to explain items" itself was never reproduced, only sentences spoilt in the same way.

### Light mode as the approved mockup (2026-12-26)
The owner approved `local/orb-mockup.html` (not in Git). Light mode now uses its drawing code: the same shaders, sparks, strands, fly-in and moods, in plain WebGL without three.js.
- **Files**: `components/hall/web.ts` places the entries, `app/hall/light/orb.ts` draws, `Inside.tsx` joins both to the page, `page.tsx` and `light.module.css` are the page. `Mic.tsx` and the listening are untouched; CSS alone puts its button into the field.
- **Layout**: one neuron per topic that holds something. Each entry has dice of its own, from its id, and a topic grows in steps of a sixth, so a new entry moves about 2 % of the others. Room between lights is measured as the viewer sees it: with 300 entries on 1600 x 900 half of them have 44 px or more to the next, and the lights shrink a little where it is full.
- **Load**, a real window of 1699 x 935 at scale 1.5, made-up entries, `local/measurements/window.jsonl`. The old light mode was measured again the same day, because its earlier numbers (2.5, 1.6 %, 490 MB) came from other moves:

  | | old | mockup as it was | new, 70 entries | new, 300 entries |
  |---|---|---|---|---|
  | in use | 1.2 to 1.3 % | 21.6 to 22.5 % | 4.7 to 4.8 % | 4.5 to 4.7 % |
  | thinking | 16.0 % | 23.2 % | 4.7 % | 2.7 % |
  | at rest | 0.0 % | 0.0 % | 0.2 % | 0.1 % |
  | hidden | 0 % | 0 % | 0 % | 0 % |
  | memory in use | 757 to 839 MB | 420 MB | 416 to 419 MB | 454 to 456 MB |

- **Why the mockup cost 22 %**: not the drawing. The NVIDIA chip draws, the AMD chip runs the screen, and the whole window was copied from one to the other for each picture. `desynchronized: true` gives the canvas a surface of its own, so only the canvas is copied, and that costs by its size. So it is drawn with at most 0.7 million pixels and stretched: a little softer than the mockup when looked at closely. Fewer sparks were not needed. `MOST` in `orb.ts` is the number to change.
- **When it stops**: 14 s after the last move or word, at once when hidden, and after about 2 s when a board, the vault or the list is open. An audit that runs for minutes shows as "Working", but the orb rests.
- **The book face** (EB Garamond, OFL) lies in `app/hall/fonts/` and is used by the hall too. The other three faces of the hall are still fetched by Next when it builds, never when the page runs.
- **Listening there**, tested with `tools/hall_ears.py named --page "http://localhost:3110/hall/light?x="`: all of the sound arrives. But the running M.E.R.L.I.N. held the graphics card, so the test copy only got the small ears (Parakeet), and those often stop after the name: 26 and 13 of 92 words wrong in light mode, 49 in the hall. So it isn't light mode. **Still open**: the same run with the large ears (0 wrong in the hall on Dec 25), with M.E.R.L.I.N. stopped, and what to do when only the small ears fit.
- **Pictures**: `local/screenshots/light/side-by-side.png`, and `mock-*.png` beside `new-*.png`.

### No background sound, and an untouched microphone (2026-12-26, midday)
The only background sound in the whole app was the hall's fire: a loop of 12 seconds made by the page (`components/hall/sound.ts`). No wind, no other loop, no sound files; light mode never had any. The fire and what made it are gone.
- **Effects**: all go through `begin` in `sound.ts`. Under 0.9 s each, about half as loud as before or less (the slammed door went from a peak of 0.52 to 0.16), and the sound card sleeps in between. None starts while the talk button is held or the listener reports speech (`talking`, called by `Mic.tsx`), and one that sounds fades out in 0.05 s. The banker's own work at the counter is silent now, because it repeated for as long as the vault was open; what he is asked for can still be heard.
- **Microphone** (`ears.ts`): opened with echo canceller, noise reduction and automatic volume all off. Before, the last two were always on. The setting "Noise reduction" is gone; sensitivity stays, and at 50 it changes nothing. The second stream, with all three, is only open while Merlin speaks or an effect sounds, and either of them can end without closing it for the other.
- **Listener** (`always.py`): each frame is marked 0 (quiet), 1 (his voice) or 2 (an effect). With a 2 the words are read from the plain sound, and the cleaned one only tells whether anybody spoke. An effect alone never counts as speech.
- **Checked without a speech model** (`local/dev/mic_page.cjs`): seven of the owner's recordings through both builds, comparing what the page sends on with the recording. New, in the hall and in light mode: no change in loudness, and the difference is 60 dB below the voice, which is rounding. Old: up to 10 dB louder, and a difference only 4 dB below it. Marks and canceller were on only around the three effects. The speech finder still finds all 15 sentences when they are 36 dB softer (`local/dev/quiet_voice.py`).
- One run in light mode lost 1.5 s of sound in its first five seconds, while two test browsers loaded side by side and before any effect. Alone it lost nothing.
- **Load**, a real window listening at rest, made-up entries, old and new build in turn (`local/dev/sound_meter.py`):

  | | hall, before | hall, after | light mode, before | light mode, after |
  |---|---|---|---|---|
  | processor | 3.6, 3.8, 4.5 % | 3.1, 3.2, 3.7 % | 0.6 to 0.7 % | 0.7 to 0.9 % |
  | memory | 1760 to 1785 MB | 1782 to 1813 MB | 395 to 492 MB | 396 to 497 MB |

  So the hall needs perhaps half a percent less processor, though the runs overlap, and memory is the same within what differs from run to run. In light mode nothing changed, as expected. One graphics reading of the new hall was a broken counter value; the others were the same before and after (about 16 %). The first light-mode round overlapped with tests and was repeated.

- **Still open: the recordings with the large ears.** M.E.R.L.I.N. was running and had the graphics card, and the owner wanted no test with the backup model. `tools/hall_ears.py` now refuses in that case. With M.E.R.L.I.N. stopped: `local/briefenv/Scripts/python tools/hall_ears.py check --loud` plays all 15 in the hall and in light mode, with his name first, while he talks, and with effects (new scene `effects`), in about 15 minutes. Wanted: 0 or 1 of 92 words wrong in each. The tool itself was tried with a stand-in for the speech model (`local/dev/ears_dry.py`): effects sound before and after a sentence, none starts within one, and each of three sentences arrives once.

### Files between Claude and ChatGPT (2026-12-31)
Any file one AI sends can be opened by the others. How it works is in `README.md`, "Files between your AIs".
- **What the two really take** (their documents, and tests others published): Claude reads text and images from an answer and fetches the rest by link in its sandbox. ChatGPT hands files over only through `openai/fileParams`, because its sandbox has no network, so `request_upload` never worked there. That ChatGPT opens a file inside an answer isn't in OpenAI's documents.
- **Decided on the owner's word**: an entry that only waits for the export question no longer keeps its files from Claude, ChatGPT, Claude Code and Codex. The owner's own switch, on an entry or a topic, still does.
- **Tested with real files through the public address**: STEP 9.8 MB, .blend 94.7 MB, ZIP 52 MB, PDF, PNG, and a STEP of 71 MB that was already stored. All came back with the same SHA-256. The tool calls went to the hub under each agent's name, the bytes through the tunnel. In the real hall: dropped as a new entry, dropped onto an open one, downloaded.
- **Uploads can break off on the way** (2 of 4 chunks of the .blend, before they reached the hub). Going on from where it stood worked, as the answer of `request_upload` explains.

### The daily backup works again (2026-12-31)
The scripts are outside the repo, beside the backups. No backup had been finished since 2026-12-22, 22:10; that one was restored completely as a check.
- **Cause**: on Dec 23 three Python test environments with 119,000 files came into `local/`. The backup took them along and ran past the task's limit of one hour. Windows then ended the hidden console but not the script, and the next progress bar failed with "No process is on the other end of the pipe" (0xE9). Reproduced by itself: with progress bars that error, without them none.
- **Now**: no progress bars, nothing written to a screen. Python environments under `local/` are left out, and `python-environments.txt` in the backup lists their packages. The task may take 3 hours, and the script gives up by itself after 2.5 and says at which step. Each step is in `backup.log`, the result in `last-run.txt`. The popup for real failures is still there and comes after the private temporary folder is gone.
- **It may run while M.E.R.L.I.N. works**: the database copy and its checksums come from one snapshot (before, an entry that came in meanwhile made the backup fail). A file deleted meanwhile is left out and named in the log, a busy one is tried five times, and more than 100 gone stop it.
- **Old large archives** are only removed when no kept daily file needs them (`which-large-archive.csv`). Before, the next good run would have removed one that older backups need.
- **Proven**: run by the real scheduled task in 24.6 minutes, then restored separately from OneDrive into a temporary folder and a database of its own.
- **Good to know**: Windows shows result 0 for the task even when the backup failed, because the hidden console doesn't pass the script's result on. Believe `last-run.txt`. Windows PowerShell can't start with no console at all, so it has one without a window.

## Left
0. **Files, in the real chats**: refresh the connector in Claude and in ChatGPT, then ask each for a file the other sent, and let ChatGPT send a STEP. Neither has been tried in the apps themselves: ChatGPT's hand-over was only tested with a stand-in for its storage.
   - **"Go deeper" by voice**: it runs now, but was only tested typed. A few loose claims are still possible from the fast models.
   - **Sorting stops at every start of the hub** (`sorting stopped: DataError` in its log): one entry has a metric `NaN` in its stored context, which Postgres refuses as JSON. Seen on 2026-12-31, not fixed.
1. **The fifteen recordings with the large ears**, after the change to the microphone: see "No background sound" above for the command.
2. **Grok for real**: the short prompt and the 4 steps have not been tried with him. Watch the first answer after his week has started again: if he often stops without one, raise `max_steps` by one.
3. **A live answer takes about 15 s.** 13 of them are Gemini's program searching and thinking.
4. **Codex** as a second opinion has never been tried for real: `.venv\Scripts\python tools\try_cli.py codex`. When: see the private notes.
5. **The owner's own voice**: the fifteen sentences are read and are what `tools/hall_ears.py` plays. The timings of answers come from a computer voice.
6. **A real game, a real solver and the pause button**: only tested with a stand-in. The hub refuses the button's address to anything but the hall and the dashboard, so it has to be pressed there.
7. **Light mode with the real services**: tried in a browser with made-up answers, and once with the owner's real list of entries (read only). The new hall runs since 2026-12-31, and the launcher's new order went through to "Ready".
8. **The hall's crash has no known cause.** It was seen twice, both times in a test browser: once minimised with little memory free, and once on Dec 25 with about 5 GB free, on a page that had already failed on purpose. Twelve repeats with the exit codes watched did not crash. The next one in the real hall is written down.

## Good to know
- **Testing uses the allowance.** A question that is looked up costs Gemini's plan about 12,000 to 18,000 tokens. The hub doesn't count test runs, but Google does. `[windows]` is only a guess, for Claude and ChatGPT; the real numbers are in `local/settings/merlin.toml`. The free key has a daily limit for each of the two fast models and one in all, also guesses.
- **Tests leave at least half to the owner** (`[tests]`): `tools/twenty_questions.py`, `tools/go_deeper.py` and `tools/try_cli.py` stop at 50% of what the provider itself says, ask no plan while that can't be read, and never ask Grok; answers are kept in `local/test-answers.json` and played again. Changing `[quick]` or the instructions makes them new. `briefing/tests/__init__.py` cuts the unit tests off from the running router; before that, one of them asked Google for real.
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

`local/dev/restart.ps1 router` or `briefing` does the first two; start it with `Start-Process` or with its output into a file, not through a pipe: that never ends.

| Tests | Command | Last result |
|---|---|---|
| Router | `.venv\Scripts\python -m pytest -q tests` | 247 passed |
| Hub | `bash local/dev/hubtests.sh v2`, then `v1` | 232 each, 35 skipped; `dbtests.sh` runs those with a throwaway database, 3 skipped |
| Briefing and voice | `bash local/dev/brief.sh` | 295 passed |
| Hall | `cd frontend; npm test; npx tsc --noEmit` | 73 passed, no type errors |

`bash local/dev/all.sh` runs all four side by side in half a minute, and `bash local/dev/commit.sh "<message>"` runs Betterleaks, commits and pushes. `tools/load.py` measures what each part asks of the computer.

`local/dev/` is only on the owner's computer. Without it: `python -m unittest briefing.tests.test_talk` and the other files in `briefing/tests`, and `docker compose exec backend python -m unittest discover -s tests`.

## Never publish
`local/`, `frontend/public/models/mine/`, `design-refs/`, `CLAUDE.md`, `.env`, `.env.agents`. Git ignores them all. No real limits or caps either: they belong in `local/settings/merlin.toml`. No real design figures, project names, amounts or private questions in code, tests, commit messages or this file: examples are made up. Before each commit, look at `git diff --cached --name-only` and run Betterleaks over the staged changes.
