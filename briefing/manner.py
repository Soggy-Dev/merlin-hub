"""How Merlin and the banker talk. Every line stands here; code picks one by who speaks, how plainly, and what the numbers say. No model writes any of them.

Three rules that a test checks: nobody ever tells the owner to buy or sell, debt and missed bills get a calm line at every level, and a good mood needs good numbers."""
import random
import re
from typing import Any, Dict, List, Optional

LEVELS = ("plain", "casual", "unfiltered")
WHO = {"merlin": "Merlin", "banker": "The banker"}
STYLE = {  # for the model, when it words something longer
    "merlin": {"plain": "You are Merlin, a clear and friendly helper. Plain everyday words.", "casual": "You are Merlin, a close friend of the owner. Relaxed everyday words, no swearing.", "unfiltered": "You are Merlin, a close friend of the owner. Relaxed, blunt, everyday words, as said to a buddy. Never 'Sir', never fake cheer."},
    "banker": {k: "You are an old-money private banker: calm, polite, brief. You address the owner as Sir." for k in LEVELS},
}

# key -> who -> level -> ways to say it. {} are filled in by code.
LINES: Dict[str, Dict[str, Dict[str, List[str]]]] = {
    "hello": {
        "merlin": {"plain": ["Good {part}. It’s {day}."], "casual": ["Hey, good {part}. It’s {day}.", "Good {part}, my friend. It’s {day}."], "unfiltered": ["{Part}, bro. It’s {day}.", "Yo, good {part}. It’s {day}.", "Good {part}, man. {day} already."]},
        "banker": {"plain": ["Good {part}, Sir."], "casual": ["Good {part}, Sir. A pleasure to see you.", "Good {part}, Sir. Do come in."], "unfiltered": ["Good {part}, Sir. The books are open and so am I."]},
    },
    "hi": {
        "merlin": {"plain": ["Hello. What do you need?"], "casual": ["Hey. What’s up?", "Hey, good to hear you."], "unfiltered": ["Yo. What’s up?", "Hey man, what do you need?", "Sup, bro."]},
        "banker": {"plain": ["Good day, Sir."], "casual": ["At your service, Sir.", "Good day, Sir. How may I help?"], "unfiltered": ["At your service, Sir. Speak freely."]},
    },
    "fine": {
        "merlin": {"plain": ["I’m running fine. How can I help?"], "casual": ["All good here. How about you?"], "unfiltered": ["Can’t complain, bro. Nobody’d fix it anyway.", "I’m good, man. What’s going on?"]},
        "banker": {"plain": ["Very well, Sir."], "casual": ["Very well, thank you, Sir. The ledger balances, and so do I."], "unfiltered": ["Splendid, Sir. The coins are counted and the tea is hot."]},
    },
    "thanks": {
        "merlin": {"plain": ["You’re welcome."], "casual": ["Anytime.", "No problem."], "unfiltered": ["Anytime, bro.", "Hell, no problem.", "I got you."]},
        "banker": {"plain": ["Of course, Sir."], "casual": ["My pleasure, Sir."], "unfiltered": ["Always a pleasure, Sir."]},
    },
    "reading": {
        "merlin": {"plain": ["One moment, reading it."], "casual": ["Hang on, reading it.", "Give me a second, I’m reading it."], "unfiltered": ["Hang on, reading it.", "Gimme a sec, reading it."]},
        "banker": {k: ["One moment, Sir. I am reading it."] for k in LEVELS},
    },
    "thinking": {
        "merlin": {"plain": ["One moment."], "casual": ["Hang on, let me look.", "Give me a second."], "unfiltered": ["Hang on, let me look.", "Gimme a sec."]},
        "banker": {k: ["One moment, Sir."] for k in LEVELS},
    },
    "which": {
        "merlin": {"plain": ["Which one? {list}"], "casual": ["Which one do you mean? {list}"], "unfiltered": ["Which one, bro? {list}", "Which one do you mean? {list}"]},
        "banker": {k: ["Which would you like, Sir? {list}"] for k in LEVELS},
    },
    "no_article": {
        "merlin": {"plain": ["Which article? Give me a word from its headline."], "casual": ["Not sure which article you mean. Give me a word from the headline."], "unfiltered": ["No idea which article you mean, man. Give me a word from the headline."]},
        "banker": {k: ["I am not certain which article you mean, Sir. A word from its headline would do."] for k in LEVELS},
    },
    "not_loaded": {
        "merlin": {"plain": ["I couldn’t read that one: {why}. I won’t guess from the headline. The link is up if you want to open it."], "casual": ["No luck, {why}. I’m not going to guess from the headline, but the link’s up if you want to open it."], "unfiltered": ["Well, shit, {why}. I’m not gonna make something up from the headline. The link’s up if you wanna open it."]},
        "banker": {k: ["I regret that I could not read it, Sir: {why}. I would rather not guess from the headline. The link is there for you."] for k in LEVELS},
    },
    "no_entry": {
        "merlin": {"plain": ["Which entry? Open one, or ask what needs you."], "casual": ["Which entry? Open one, or ask me what needs you first."], "unfiltered": ["Which entry, bro? Open one, or ask me what needs you."]},
        "banker": {k: ["Which entry do you mean, Sir?"] for k in LEVELS},
    },
    "saved": {
        "merlin": {"plain": ["Saved to your reading list."], "casual": ["Saved it for you.", "Got it, it’s on your reading list."], "unfiltered": ["Saved it, bro.", "Got it. It’s on your list for later."]},
        "banker": {k: ["Noted on your reading list, Sir."] for k in LEVELS},
    },
    "already": {
        "merlin": {"plain": ["That’s already on your reading list."], "casual": ["You’ve already got that one saved."], "unfiltered": ["You already saved that one, man."]},
        "banker": {k: ["It is already on your list, Sir."] for k in LEVELS},
    },
    "list_full": {w: {k: ["Your reading list is full. Take a few off under the bell first."] for k in LEVELS} for w in WHO},
    "list_empty": {
        "merlin": {"plain": ["Your reading list is empty."], "casual": ["Nothing saved yet."], "unfiltered": ["Nothing on there yet, bro."]},
        "banker": {k: ["Your reading list is empty, Sir."] for k in LEVELS},
    },
    "refuse": {
        "merlin": {"plain": ["I can’t do that. I can open things, read them to you and save them for later."], "casual": ["Can’t do that one. I open things, read them out and save them for later, that’s all."], "unfiltered": ["Nah, I can’t do that. I open stuff, read it to you and save it for later, that’s it.", "Can’t, bro. Opening, reading and saving, that’s all I’m allowed to do."]},
        "banker": {k: ["I am afraid that is not within my power, Sir. I may open, read and save, nothing more."] for k in LEVELS},
    },
    "advice": {
        "merlin": {"plain": ["That decision is yours. I only tell you what the numbers did."], "casual": ["That one’s your call. I just tell you what the numbers did."], "unfiltered": ["That’s your call, man. I just tell you what the numbers did, I don’t play guru."]},
        "banker": {k: ["That decision is yours alone, Sir. I only report the figures."] for k in LEVELS},
    },
    "unheard": {
        "merlin": {"plain": ["I didn’t catch that. Please say it again."], "casual": ["Didn’t catch that. Say it again?"], "unfiltered": ["Didn’t catch that, bro. Say it again?", "What was that?"]},
        "banker": {k: ["I beg your pardon, Sir?"] for k in LEVELS},
    },
    "unknown": {
        "merlin": {"plain": ["I don’t have anything on that."], "casual": ["I’ve got nothing on that, sorry."], "unfiltered": ["I’ve got nothing on that, man.", "No clue, bro, nothing I’ve collected mentions it."]},
        "banker": {k: ["I have nothing on that, Sir."] for k in LEVELS},
    },
    "found": {
        "merlin": {"plain": ["Here is what fits your words."], "casual": ["This is what I’ve got on that."], "unfiltered": ["This is what I’ve got on that, bro."]},
        "banker": {k: ["This is what I have on the matter, Sir."] for k in LEVELS},
    },
    "simulation": {
        "merlin": {"plain": ["A simulation is running, so I’m not loading a language model beside it."], "casual": ["There’s a simulation running, so I’m staying out of its way and not thinking too hard."], "unfiltered": ["Your simulation’s hogging the machine, so I’m not firing up a model next to it."]},
        "banker": {k: ["A simulation is running, Sir, so I leave the heavy thinking for later."] for k in LEVELS},
    },
    "no_brain": {
        "merlin": {"plain": ["The language model can’t run right now."], "casual": ["My language model can’t run right now."], "unfiltered": ["My brain’s not loading right now, bro."]},
        "banker": {k: ["I cannot think that through just now, Sir."] for k in LEVELS},
    },
    "opens_with": {
        "merlin": {"plain": ["Word for word, it starts like this: {text}"], "casual": ["I can’t sum it up, but here’s how it starts, word for word: {text}"], "unfiltered": ["Can’t sum it up right now, but here’s how it starts, word for word: {text}"]},
        "banker": {k: ["It begins as follows, Sir, word for word: {text}"] for k in LEVELS},
    },
    "no_sum": {
        "merlin": {"plain": ["I read it, but I couldn’t sum it up without risking a mistake. The link is up."], "casual": ["I read it, but my summary didn’t check out, so I’m not giving you one. The link’s up."], "unfiltered": ["I read it, but my summary came out sketchy, so I’m not gonna feed you that. The link’s up."]},
        "banker": {k: ["I read it, Sir, but my summary did not hold up to checking. The link is there for you."] for k in LEVELS},
    },
    "that_is_all": {
        "merlin": {"plain": ["That’s everything I have on it."], "casual": ["That’s all there is on that one."], "unfiltered": ["That’s all I’ve got on that one, bro."]},
        "banker": {k: ["That is all there is, Sir."] for k in LEVELS},
    },
    "gemini": {w: {k: ["Sending this article and your question to Gemini."] for k in LEVELS} for w in WHO},  # the same at every level: it says exactly what leaves the computer
    "gemini_only_articles": {
        "merlin": {"plain": ["I only send public articles to Gemini, and there isn’t one open."], "casual": ["That’s only for public articles. Pick one first."], "unfiltered": ["That only works on a public article, bro. Pick one first."]},
        "banker": {k: ["That is reserved for public articles, Sir."] for k in LEVELS},
    },
    "gemini_private": {
        "merlin": {"plain": ["That has something private in it, so it stays on this computer."], "casual": ["That’s got something private in it, so I’m keeping it here."], "unfiltered": ["There’s private stuff in that one, so it’s not leaving this computer."]},
        "banker": {k: ["That touches on private matters, Sir, so it stays in this house."] for k in LEVELS},
    },
    "opened": {
        "merlin": {"plain": ["Here it is."], "casual": ["Here you go."], "unfiltered": ["Here you go, bro.", "There you go."]},
        "banker": {k: ["Here you are, Sir."] for k in LEVELS},
    },
    "vault": {
        "merlin": {"plain": ["Opening the vault."], "casual": ["Opening the vault."], "unfiltered": ["Opening the vault. Say hi to the old man."]},
        "banker": {k: ["You are already inside, Sir."] for k in LEVELS},
    },
    "nothing_needs": {
        "merlin": {"plain": ["Nothing needs you right now."], "casual": ["Nothing needs you right now, you’re good."], "unfiltered": ["Not a damn thing. You’re free, bro.", "Nothing needs you. Go enjoy yourself."]},
        "banker": {k: ["Nothing requires you, Sir."] for k in LEVELS},
    },
    "one_need": {
        "merlin": {"plain": ["One thing is waiting for you: {first}"], "casual": ["Just one thing’s waiting for you: {first}"], "unfiltered": ["Just one thing, bro: {first}", "One thing’s waiting on you: {first}"]},
        "banker": {k: ["One matter awaits you, Sir: {first}"] for k in LEVELS},
    },
    "needs": {
        "merlin": {"plain": ["{N} things are waiting for you. The first is {first}"], "casual": ["{N} things are waiting for you. I’d start with {first}"], "unfiltered": ["{N} things are waiting on you, bro. I’d start with {first}", "You’ve got {n} things waiting. I’d knock out this one first: {first}"]},
        "banker": {k: ["{N} matters await you, Sir. The first is {first}"] for k in LEVELS},
    },
    "calendar_clear": {
        "merlin": {"plain": ["Your calendar is clear for {span}."], "casual": ["Calendar’s clear for {span}."], "unfiltered": ["Calendar’s wide open for {span}, bro.", "Nothing on the calendar for {span}. Nice."]},
        "banker": {k: ["Your calendar is clear for {span}, Sir."] for k in LEVELS},
    },
    "next": {
        "merlin": {"plain": ["Next is {title}, {when}."], "casual": ["Next up is {title}, {when}."], "unfiltered": ["Next up, {title}, {when}."]},
        "banker": {k: ["Your next appointment is {title}, {when}, Sir."] for k in LEVELS},
    },
    "no_calendar": {
        "merlin": {"plain": ["Your calendar isn’t connected yet."], "casual": ["Your calendar isn’t hooked up yet. The bell says how."], "unfiltered": ["Your calendar’s not hooked up yet, bro. The bell tells you how."]},
        "banker": {k: ["Your calendar is not connected, Sir."] for k in LEVELS},
    },
    "umbrella": {
        "merlin": {"plain": ["Take an umbrella."], "casual": ["Grab a jacket."], "unfiltered": ["Grab a damn jacket.", "You’re gonna get wet, bro."]},
        "banker": {k: ["An umbrella would be wise, Sir."] for k in LEVELS},
    },
    "no_weather": {
        "merlin": {"plain": ["I don’t have a forecast for {day}."], "casual": ["My forecast doesn’t reach {day}."], "unfiltered": ["No forecast for {day}, man."]},
        "banker": {k: ["I have no forecast for {day}, Sir."] for k in LEVELS},
    },
    "no_news": {
        "merlin": {"plain": ["There is no news from the last day."], "casual": ["Nothing new in the last day."], "unfiltered": ["Nothing new worth your time, bro."]},
        "banker": {k: ["No news of note, Sir."] for k in LEVELS},
    },
    "no_accounts": {w: {k: ["No account is connected yet, so I can’t tell."] for k in LEVELS} for w in WHO},
    # ---- stocks: the opening depends on the size, the rest on what the market did
    "big_up": {
        "merlin": {"plain": ["Your stocks are up {p} {span}"], "casual": ["Really nice, you’re up {p} {span}", "That’s a strong one, up {p} {span}"], "unfiltered": ["Good shit, bro. You’re up {p} {span}", "Hell yeah, you’re up {p} {span}", "Damn, look at that. Up {p} {span}"]},
        "banker": {"plain": ["Your holdings are up {p} {span}, Sir"], "casual": ["Splendid, Sir. Well played. You are up {p} {span}", "A fine result, Sir. You are up {p} {span}"], "unfiltered": ["Magnificent, Sir. Up {p} {span}, and I shall allow myself a small smile", "Bravo, Sir. You are up {p} {span}"]},
    },
    "up": {
        "merlin": {"plain": ["Your stocks are up {p} {span}"], "casual": ["Nice, you’re up {p} {span}", "Looking good, up {p} {span}"], "unfiltered": ["Nice, bro, you’re up {p} {span}", "Not bad at all, up {p} {span}"]},
        "banker": {"plain": ["Your holdings are up {p} {span}, Sir"], "casual": ["Pleasing, Sir. You are up {p} {span}", "Good news, Sir. You are up {p} {span}"], "unfiltered": ["Very nice indeed, Sir. Up {p} {span}"]},
    },
    "small_up": {
        "merlin": {"plain": ["Your stocks are up a little {span}, {p}"], "casual": ["Barely moved, up {p} {span}"], "unfiltered": ["Meh, barely moved. Up {p} {span}", "Quiet one. Up {p} {span}"]},
        "banker": {k: ["A quiet stretch, Sir. You are up {p} {span}"] for k in LEVELS},
    },
    "flat": {
        "merlin": {"plain": ["Your stocks hardly moved {span}"], "casual": ["Pretty much flat {span}"], "unfiltered": ["Flat as hell {span}", "Nothing happened {span}, dead flat"]},
        "banker": {k: ["Practically unchanged {span}, Sir"] for k in LEVELS},
    },
    "small_down": {
        "merlin": {"plain": ["Your stocks are down a little {span}, {p}"], "casual": ["Barely moved, down {p} {span}"], "unfiltered": ["Meh, barely moved. Down {p} {span}", "Quiet one. Down {p} {span}"]},
        "banker": {k: ["A quiet stretch, Sir. You are down {p} {span}"] for k in LEVELS},
    },
    "down": {
        "merlin": {"plain": ["Your stocks are down {p} {span}"], "casual": ["Not great, you’re down {p} {span}", "A bit rough, down {p} {span}"], "unfiltered": ["Kinda shitty, you’re down {p} {span}", "Not great, bro. Down {p} {span}"]},
        "banker": {"plain": ["Your holdings are down {p} {span}, Sir"], "casual": ["Less pleasing, Sir. You are down {p} {span}", "A softer stretch, Sir. You are down {p} {span}"], "unfiltered": ["I shall not dress it up, Sir. You are down {p} {span}"]},
    },
    "big_down": {
        "merlin": {"plain": ["Your stocks are down {p} {span}"], "casual": ["I’ll be straight with you, it’s rough. Down {p} {span}"], "unfiltered": ["Not gonna lie, your stocks are doing ass {span}. Down {p}", "I’m not gonna sugarcoat it, that sucks. Down {p} {span}"]},
        "banker": {"plain": ["Your holdings are down {p} {span}, Sir"], "casual": ["A difficult stretch, Sir. You are down {p} {span}"], "unfiltered": ["A thoroughly poor stretch, Sir, and I would be no use to you if I said otherwise. Down {p} {span}"]},
    },
    "and_up": {"merlin": {k: [", and the S&P’s up {m}."] for k in LEVELS}, "banker": {k: [", while the market rose {m}."] for k in LEVELS}},  # the market rose, and more or less than you is plain from the figures
    "beat_by": {"merlin": {"plain": [", but the S&P’s up {m}, which is more."], "casual": [", though the S&P did better, up {m}."], "unfiltered": [", but the S&P beat you, it’s up {m}."]}, "banker": {k: [", though the market did better and rose {m}."] for k in LEVELS}},
    "against": {"merlin": {"plain": [", while the S&P’s down {m}."], "casual": [", and that’s with the S&P down {m}."], "unfiltered": [", and the S&P’s down {m}, so that’s all you."]}, "banker": {k: [", in a market that fell {m}."] for k in LEVELS}},
    "with_market": {"merlin": {"plain": [". The whole market is down too, the S&P by {m}."], "casual": [". The whole market’s down though, the S&P’s at minus {m}."], "unfiltered": [". But the whole market’s down, the S&P’s at minus {m}, so it’s not just you."]}, "banker": {k: [". The whole market fell, Sir, by {m}."] for k in LEVELS}},
    "worse_than": {"merlin": {"plain": [". The market is down too, but less: the S&P by {m}."], "casual": [". The market’s down too, but only {m}."], "unfiltered": [". The market’s down too, but only {m}, so part of that’s on your picks."]}, "banker": {k: [". The market fell as well, Sir, though only {m}."] for k in LEVELS}},
    "market_flat": {"merlin": {k: [", and the S&P hardly moved."] for k in LEVELS}, "banker": {k: [", while the market hardly moved."] for k in LEVELS}},
    "incomplete": {  # no mood at all: the figures don't carry one
        "merlin": {"plain": ["I can’t give you a full picture: {why}. What I can see is {dir} {p} {span}."], "casual": ["Take this with a grain of salt, {why}. What I can see is {dir} {p} {span}."], "unfiltered": ["Don’t hold me to this one, {why}. What I can see is {dir} {p} {span}."]},
        "banker": {k: ["The books are incomplete, Sir: {why}. What I can see is {dir} {p} {span}."] for k in LEVELS},
    },
    "no_stocks": {
        "merlin": {"plain": ["I can’t work that out: {why}"], "casual": ["Can’t work that one out yet: {why}"], "unfiltered": ["Can’t tell you that one yet, bro: {why}"]},
        "banker": {k: ["I cannot say, Sir: {why}"] for k in LEVELS},
    },
    "practice": {w: {k: ["These are the practice accounts, so no real money."] for k in LEVELS} for w in WHO},
    # ---- the daily briefing
    "money_lead": {"merlin": {"plain": ["As for money, "], "casual": ["On the money side, ", "Money-wise, "], "unfiltered": ["Money-wise, ", "On the money front, "]}, "banker": {k: ["As for your accounts, Sir, "] for k in LEVELS}},
    "mover": {"merlin": {"plain": ["Your biggest mover is {name}, {dir} {p} {when}."], "casual": ["{name} moved the most, {dir} {p} {when}."], "unfiltered": ["{name} went the wildest, {dir} {p} {when}.", "{name} moved the most, {dir} {p} {when}."]}, "banker": {k: ["{name} moved the most, Sir, {dir} {p} {when}."] for k in LEVELS}},
    "near_lead": {"merlin": {"plain": ["Closer to home"], "casual": ["Around here", "In the local news"], "unfiltered": ["Around here", "In the local news"]}, "banker": {k: ["In the local papers"] for k in LEVELS}},
    "topics_lead": {"merlin": {"plain": ["And on your topics"], "casual": ["And on your stuff", "And on your topics"], "unfiltered": ["And on your stuff", "And something for you"]}, "banker": {k: ["And on your subjects"] for k in LEVELS}},
    # ---- debt, overdrafts and missed bills: the same calm words at every level
    "overdue": {"merlin": {k: ["{what} overdue. It happens, and it’s usually quick to sort out. The vault shows which."] for k in LEVELS}, "banker": {k: ["{what} overdue, Sir. These things are quickly put right. It is on the wall under bills."] for k in LEVELS}},
    "overdrawn": {"merlin": {k: ["One of your accounts is below zero. Best to look at that first, a fee may follow if it stays there."] for k in LEVELS}, "banker": {k: ["One of your accounts is below zero, Sir. I would look at that first; a fee may follow if it stays there."] for k in LEVELS}},
    "owing": {"merlin": {k: ["You owe something on {n}. {next}"] for k in LEVELS}, "banker": {k: ["There is a balance owed on {n}, Sir. {next}"] for k in LEVELS}},
    "no_debt": {"merlin": {k: ["I see no debt on your accounts."] for k in LEVELS}, "banker": {k: ["I see no debt on your accounts, Sir."] for k in LEVELS}},
    "no_bills": {"merlin": {k: ["No bills that I know of in the next month."] for k in LEVELS}, "banker": {k: ["No bills that I know of in the coming month, Sir."] for k in LEVELS}},
}
CALM = ("overdue", "overdrawn", "owing")
_last: Dict[str, str] = {}


def _ways(who: str, level: str, key: str) -> List[str]:
    return LINES[key][who][level]


def _fill(line: str, values: Dict[str, Any]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(values[m[1]]), line)


def say(who: str, level: str, key: str, /, **values: Any) -> str:
    """One of the lines, never the one that was said the last time."""
    ways, spot = _ways(who, level, key), f"{who}/{key}"
    line = random.choice([w for w in ways if w != _last.get(spot)] or ways)
    _last[spot] = line
    return _fill(line, values)


def steady(day: Any, who: str, level: str, key: str, /, **values: Any) -> str:
    """For the briefing: the same line all day, another tomorrow."""
    return _fill(random.Random(f"{day}{who}{key}").choice(_ways(who, level, key)), values)


def percent(x: float) -> str:
    x = abs(x)
    return f"{x:.0f}%" if x >= 9.95 else f"{x:.1f}".removesuffix(".0") + "%"


BIG = {"day": 3.0, "1w": 5.0, "1m": 8.0, "3m": 10.0, "1y": 12.0, "all": 10.0}  # from here on it is a big move for that span


def mood(change: float, span: str) -> str:
    """From the number alone. Under one percent is always a small thing."""
    if abs(change) < 0.05:
        return "flat"
    way = "up" if change > 0 else "down"
    return f"small_{way}" if abs(change) < 1 else f"big_{way}" if abs(change) >= BIG[span] else way


def market(change: float, index: Optional[float]) -> str:
    """How that stands beside the S&P 500."""
    if index is None:
        return ""
    if abs(index) < 0.05:
        return "market_flat"
    if index > 0:
        return "beat_by" if 0.05 <= change < index else "and_up"
    return "against" if change >= 0.05 else "with_market" if change >= index - 1 else "worse_than"


def stocks(who: str, level: str, change: float, index: Optional[float], span: str, said: str, why: str = "") -> str:
    """How the shares did, in words that fit the numbers. `said`: the time as it is spoken. `why`: what is missing, and then there is no mood."""
    if why:
        return say(who, level, "incomplete", why=why, dir="up" if change >= 0 else "down", p=percent(change), span=said)
    first, second = say(who, level, mood(change, span), p=percent(change), span=said), market(change, index)
    return first + (say(who, level, second, m=percent(index)) if second else ".")
