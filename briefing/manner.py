"""How Merlin and the banker talk. Every line stands here; code picks one by who speaks and what the numbers say. No model writes any of them.

Merlin is a calm butler: short, a little dry, honest, "Sir" about once in a reply, no slang. The banker is an old-fashioned private banker: more formal, and he never shortens a word ("I am", not "I'm"), so the two don't sound alike.
Three rules that a test checks: nobody ever tells the owner to buy or sell, debt and missed bills get one calm line, and a good mood needs good numbers."""
import random
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

WHO = {"merlin": "Merlin", "banker": "The banker"}
STYLE = {  # for the model, when it words something longer
    "merlin": "You are Merlin, the owner's butler: calm, courteous, brief, a little dry, and honest. Plain modern English, no slang, no swearing, no exclamation marks. Never flatter, never judge, never cheer up bad news. Say 'Sir' once at most.",
    "banker": "You are the owner's private banker of the old school: formal, polite, brief. Never shorten words (write 'I am', not 'I'm'). No slang, no exclamation marks, no flattery. Say 'Sir' once at most.",
}

EAR = ("It is read out, so write for the ear: whole, connected sentences in everyday words, joined with words such as 'so', 'because' or 'which means'. No lists, brackets or markup. "
       "Where a number would mean little to a listener, say in a few words what it means, but only from what stands in the notes.")

# key -> who -> ways to say it. {} are filled in by code.
LINES: Dict[str, Dict[str, List[str]]] = {
    "hello": {"merlin": ["Good {part}, Sir. It’s {day}."], "banker": ["Good {part}, Sir. Today is {day}."]},
    "hi": {"merlin": ["Good day, Sir. What can I do for you?", "At your service, Sir."], "banker": ["Good day to you, Sir. How may I be of assistance?", "A pleasure to see you, Sir. Pray, what do you require?"]},
    "fine": {"merlin": ["All systems in order, Sir. Kind of you to ask.", "Quite well, Sir. Nothing is on fire."], "banker": ["Very well, thank you, Sir. The ledger balances, and so do I.", "In excellent order, Sir, as are the books."]},
    "thanks": {"merlin": ["Not at all, Sir.", "Of course, Sir."], "banker": ["It is my pleasure, Sir.", "You are most welcome, Sir."]},
    "reading": {"merlin": ["One moment, Sir. I’m reading it.", "Reading it now, Sir."], "banker": ["One moment, if you please, Sir. I am reading it."]},
    "thinking": {"merlin": ["One moment, Sir.", "Let me see, Sir."], "banker": ["One moment, if you please, Sir.", "Permit me to look, Sir."]},
    "called": {"merlin": ["Yes, Sir?"], "banker": ["At your service, Sir."]},
    "their_latest": {"merlin": ["{name} last sent this, Sir: {title}"], "banker": ["{name} last delivered the following, Sir: {title}"]},
    "sim_on": {"merlin": ["Not yet, Sir. {name} is still running."], "banker": ["Not as yet, Sir. {name} is still at work."]},
    "sim_off": {"merlin": ["No simulation is running, Sir."], "banker": ["No simulation is under way, Sir."]},
    "ask_grok": {"merlin": ["I’ve put it to Grok, Sir. The answer will be filed as an entry in a minute or so."], "banker": ["I have put it to Grok, Sir. The answer shall be filed as an entry within a minute or so."]},
    "none_theirs": {"merlin": ["I have nothing from {name}, Sir."], "banker": ["I hold nothing from {name}, Sir."]},
    "which": {"merlin": ["Which one, Sir? {list}"], "banker": ["Which would you care for, Sir? {list}"]},
    "no_article": {"merlin": ["I’m not sure which article you mean, Sir. A word from the headline would help."], "banker": ["I am not certain which article you mean, Sir. A word from its headline would suffice."]},
    "not_loaded": {"merlin": ["I couldn’t read that one, Sir: {why}. I’d rather not guess from the headline, but the link is up."], "banker": ["I regret that I could not read it, Sir: {why}. I should not care to guess from the headline. The link is there for you."]},
    "no_entry": {"merlin": ["Which entry, Sir? Open one, or ask what needs you."], "banker": ["Which entry do you have in mind, Sir?"]},
    "saved": {"merlin": ["Saved for later, Sir.", "It’s on your reading list, Sir."], "banker": ["I have entered it on your reading list, Sir."]},
    "already": {"merlin": ["You’ve already saved that one, Sir."], "banker": ["It is already on your list, Sir."]},
    "list_full": {"merlin": ["Your reading list is full, Sir. Take a few off under the bell first."], "banker": ["Your reading list is full, Sir. A few would have to come off first, under the bell in the hall."]},
    "list_empty": {"merlin": ["Your reading list is empty, Sir."], "banker": ["There is nothing on your reading list, Sir."]},
    "refuse": {"merlin": ["That one is beyond me, Sir. I open things, read them out and save them for later.", "I can’t do that, Sir. Opening, reading and saving is all I’m permitted."], "banker": ["I am afraid that is not within my power, Sir. I may open, read and save, nothing more."]},
    "advice": {"merlin": ["That decision is yours, Sir. I only report what the numbers did."], "banker": ["That decision rests with you alone, Sir. I merely keep the figures."]},
    "no_odds": {"merlin": ["Nobody can know that, Sir, and I won’t invent odds. What I can give you is the facts.", "I can’t see the future, Sir, and anyone who says so is selling something. Here is where it stands."], "banker": ["No one can know that, Sir, and I should not presume to name odds. Permit me to give you the facts."]},
    "unheard": {"merlin": ["I didn’t catch that, Sir. Once more?"], "banker": ["I beg your pardon, Sir?"]},
    "unknown": {"merlin": ["I have nothing on that, Sir."], "banker": ["I regret that I have nothing on the matter, Sir."]},
    # ---- general questions, see general.py
    "no_topic": {"merlin": ["About what, Sir?", "Whom or what do you mean, Sir?"], "banker": ["Upon which subject, Sir?", "Of whom or what do you speak, Sir?"]},
    "unclear": {"merlin": ["I’m not sure I heard that right, Sir. Would you say it again?"], "banker": ["I fear I did not hear that rightly, Sir. Would you be so good as to repeat it?"]},
    "deeper": {"merlin": ["Shall I go deeper?", "I can go deeper, if you like."], "banker": ["Shall I go into more detail?", "I should be glad to say more."]},
    "unsure": {"merlin": ["I don’t know that for certain, Sir. Shall I look it up?"], "banker": ["I do not know that for certain, Sir. Shall I look it up?"]},
    "not_found": {"merlin": ["I looked, Sir, and found nothing I’d trust."], "banker": ["I have looked, Sir, and found nothing that I should trust."]},
    "cant_look": {"merlin": ["I can’t look that up just now, Sir, and I’d rather not guess."], "banker": ["I am unable to look that up at present, Sir, and I should not care to guess."]},
    "from_plan": {"merlin": ["{limits}, Sir, so I asked your Google plan."], "banker": ["{limits}, Sir, so I have consulted your Google plan."]},
    "from_grok": {"merlin": ["{limits}, Sir, so I asked Grok."], "banker": ["{limits}, Sir, so I have consulted Grok."]},
    "from_here": {"merlin": ["{limits}, Sir, so this is only from the model on this computer."], "banker": ["{limits}, Sir, so this comes only from the model on this computer."]},
    "used_up": {"merlin": ["{limits}, Sir, and I’d rather not guess."], "banker": ["{limits}, Sir, and I should not care to guess."]},
    "stays_here": {"merlin": ["I don’t know that for certain, Sir, and the question touches on something private, so I won’t send it out to look it up."], "banker": ["I do not know that for certain, Sir, and as the question touches on private matters, I shall not send it out."]},
    "very_well": {"merlin": ["Very good, Sir."], "banker": ["As you wish, Sir."]},
    "found": {"merlin": ["This is what I have on that, Sir."], "banker": ["This is what I hold on the matter, Sir."]},
    "simulation": {"merlin": ["A simulation is running, Sir, so I’m leaving the heavy thinking for later."], "banker": ["A simulation is under way, Sir. The more laborious thinking must wait."]},
    "card_taken": {"merlin": ["The graphics card is spoken for, Sir, so I’m leaving the heavy thinking for later."], "banker": ["The graphics card is otherwise engaged, Sir. The more laborious thinking must wait."]},
    "no_brain": {"merlin": ["I can’t think that through just now, Sir. The language model isn’t available."], "banker": ["I am unable to think that through at present, Sir."]},
    "opens_with": {"merlin": ["It begins like this, word for word: {text}"], "banker": ["It begins as follows, word for word: {text}"]},
    "no_sum": {"merlin": ["I read it, Sir, but my summary didn’t survive the checking, so I won’t offer it. The link is up."], "banker": ["I have read it, Sir, but my summary did not hold up to checking. The link is there for you."]},
    "that_is_all": {"merlin": ["That’s all there is on that one, Sir."], "banker": ["That is the whole of it, Sir."]},
    "no_more": {"merlin": ["That is all I can say on it with certainty, Sir, but I could tell you about {angle}."], "banker": ["That is all that I can say on the matter with certainty, Sir, though I could tell you about {angle}."]},
    "no_more_entry": {"merlin": ["That is everything I have on it, Sir, but there is a related entry I could go into: {angle}"], "banker": ["That is everything that I hold on it, Sir, though there is a related entry that I could go into: {angle}"]},
    "no_more_article": {"merlin": ["That is all the article gives, Sir, but ask me about the subject itself and I’ll tell you what I know."], "banker": ["That is all that the article gives, Sir, but ask me about the subject itself and I shall tell you what I know."]},
    "earlier": {"merlin": ["There is an earlier entry behind that, Sir, from {day}."], "banker": ["An earlier entry lies behind that, Sir, from {day}."]},
    "gemini": {w: ["Sending this article and your question to Gemini."] for w in WHO},  # the same for both: it says exactly what leaves the computer
    "gemini_only_articles": {"merlin": ["That works for public articles only, Sir. Pick one first."], "banker": ["That is reserved for public articles, Sir. Kindly choose one first."]},
    "gemini_private": {"merlin": ["There’s something private in that, Sir, so it stays on this computer."], "banker": ["That touches on private matters, Sir, and shall not leave this house."]},
    "opened": {"merlin": ["Here it is, Sir.", "There you are, Sir."], "banker": ["If you please, Sir."]},
    "vault": {"merlin": ["Opening the vault, Sir."], "banker": ["You are already inside, Sir."]},
    "nothing_needs": {"merlin": ["Nothing needs you, Sir. A rare thing.", "Nothing is waiting for you, Sir."], "banker": ["Nothing requires your attention, Sir."]},
    "one_need": {"merlin": ["Just one thing is waiting for you, Sir: {first}"], "banker": ["A single matter awaits you, Sir: {first}"]},
    "needs": {"merlin": ["{N} things are waiting for you, Sir. I’d start with {first}"], "banker": ["{N} matters await your attention, Sir. The foremost is {first}"]},
    "calendar_clear": {"merlin": ["Your calendar is clear for {span}, Sir."], "banker": ["You have no engagements for {span}, Sir."]},
    "next": {"merlin": ["Next is {title}, {when}, Sir."], "banker": ["Your next engagement is {title}, {when}, Sir."]},
    "no_calendar": {"merlin": ["Your calendar isn’t connected yet, Sir. The bell explains how."], "banker": ["Your calendar has not been connected, Sir."]},
    "umbrella": {"merlin": ["I’d take an umbrella.", "An umbrella wouldn’t go amiss."], "banker": ["An umbrella would be prudent."]},
    "no_weather": {"merlin": ["My forecast doesn’t reach {day}, Sir."], "banker": ["I have no forecast for {day}, Sir."]},
    "no_news": {"merlin": ["Nothing new in the last day, Sir."], "banker": ["There is no news of note, Sir."]},
    "no_accounts": {"merlin": ["No account is connected yet, Sir, so I can’t tell."], "banker": ["No account has been entrusted to me yet, Sir, so I cannot say."]},
    # ---- stocks: the opening depends on the size, the rest on what the market did. {are}: "You’re" or "You were", {is_}: "is" or "was"
    "big_up": {"merlin": ["{are} up {p} {span}, Sir", "A strong showing, Sir. {are} up {p} {span}"], "banker": ["A most satisfactory result, Sir. Your holdings {hold} {p} higher {span}", "I am pleased to report a rise of {p} {span}, Sir"]},
    "up": {"merlin": ["{are} up {p} {span}, Sir", "Respectable, Sir. {are} up {p} {span}"], "banker": ["Your holdings {hold} {p} higher {span}, Sir", "I may report a rise of {p} {span}, Sir"]},
    "small_up": {"merlin": ["Not much to report, Sir. {are} up {p} {span}"], "banker": ["A quiet affair, Sir. Your holdings {hold} {p} higher {span}"]},
    "flat": {"merlin": ["Hardly a ripple {span}, Sir. Practically flat"], "banker": ["Your holdings {hold} practically unchanged {span}, Sir"]},
    "small_down": {"merlin": ["Not much to report, Sir. {are} down {p} {span}"], "banker": ["A quiet affair, Sir. Your holdings {hold} {p} lower {span}"]},
    "down": {"merlin": ["{are} down {p} {span}, Sir", "On the soft side, Sir. {are} down {p} {span}"], "banker": ["Your holdings {hold} {p} lower {span}, Sir", "I must report a decline of {p} {span}, Sir"]},
    "big_down": {"merlin": ["I’m afraid it’s been rough, Sir. Down {p} {span}", "I won’t dress it up, Sir. {are} down {p} {span}"], "banker": ["I regret to report a decline of {p} {span}, Sir", "It has been a trying time, Sir. Your holdings {hold} {p} lower {span}"]},
    "ahead": {"merlin": [". The S&P managed {n}."], "banker": [". The market as a whole advanced {m}."]},
    "beat_by": {"merlin": [". The S&P did better, up {m}."], "banker": [", though the market did better and advanced {m}."]},
    "left_behind": {"merlin": [", while the S&P {is_} up {n}."], "banker": [", whereas the market advanced {m}."]},
    "against": {"merlin": [". The S&P, for its part, {is_} down {m}."], "banker": [", in a market that declined {m}."]},
    "with_market": {"merlin": [". The S&P {is_} down {m} as well, so you’re in company."], "banker": [". The market as a whole declined {m}."]},
    "worse_than": {"merlin": [". The S&P {is_} down too, though only {m}."], "banker": [". The market declined as well, though only {m}."]},
    "market_flat": {"merlin": [". The S&P hardly moved."], "banker": [", while the market scarcely moved."]},
    "incomplete": {"merlin": ["I can’t give you the full picture, Sir: {why}. What I can see is {dir} {p} {span}."], "banker": ["The books are incomplete, Sir: {why}. What I can see is {dir} {p} {span}."]},  # no mood at all: the figures don't carry one
    "no_stocks": {"merlin": ["I can’t say yet, Sir: {why}"], "banker": ["I am unable to say, Sir: {why}"]},
    "practice": {"merlin": ["These are the practice accounts, so no real money."], "banker": ["These are the practice accounts; no real money is involved."]},
    # ---- the daily briefing
    "money_lead": {"merlin": ["As for money, ", "On the money side, "], "banker": ["As for your accounts, Sir, "]},
    "mover": {"merlin": ["{name} moved the most, {dir} {p} {when}."], "banker": ["The largest movement was in {name}, {dir} {p} {when}."]},
    "near_lead": {"merlin": ["Closer to home"], "banker": ["In the local papers"]},
    "topics_lead": {"merlin": ["On your topics"], "banker": ["On your subjects"]},
    # ---- debt, overdrafts and missed bills: one calm line each, never a remark
    "overdue": {"merlin": ["{what} overdue, Sir. It’s usually quick to sort out, and the vault shows which."], "banker": ["{what} overdue, Sir. Such things are quickly put right. It is on the wall under bills."]},
    "overdrawn": {"merlin": ["One of your accounts is below zero, Sir. That’s best looked at first, as a fee may follow if it stays there."], "banker": ["One of your accounts stands below zero, Sir. I would look at that first; a fee may follow if it remains there."]},
    "owing": {"merlin": ["You owe something on {n}, Sir. {next}"], "banker": ["There is a balance owed on {n}, Sir. {next}"]},
    "no_debt": {"merlin": ["I see no debt on your accounts, Sir."], "banker": ["I find no debt on your accounts, Sir."]},
    "no_bills": {"merlin": ["No bills that I know of in the next month, Sir."], "banker": ["I know of no bills in the coming month, Sir."]},
}
CALM = ("overdue", "overdrawn", "owing")
_last: Dict[str, str] = {}


def _fill(line: str, values: Dict[str, Any]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(values[m[1]]), line)


def say(who: str, key: str, /, **values: Any) -> str:
    """One of the lines, never the one that was said the last time."""
    ways, spot = LINES[key][who], f"{who}/{key}"
    line = random.choice([w for w in ways if w != _last.get(spot)] or ways)
    _last[spot] = line
    return _fill(line, values)


def steady(day: Any, who: str, key: str, /, **values: Any) -> str:
    """For the briefing: the same line all day, another tomorrow."""
    return _fill(random.Random(f"{day}{who}{key}").choice(LINES[key][who]), values)


def until(at: str, now: Optional[datetime] = None) -> str:
    """" until 4:29 PM", with the day when that isn't today. "" when nobody knows."""
    if not at:
        return ""
    here, now = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(), (now or datetime.now(timezone.utc)).astimezone()
    days = (here.date() - now.date()).days
    return f" until {'' if not days else 'tomorrow at ' if days == 1 else f'{here:%A} at ' if days < 7 else f'{here:%B} {here.day} at '}{here:%I:%M %p}".replace(" 0", " ")


def limits(rows: List[Dict[str, Any]], now: Optional[datetime] = None) -> str:
    """Whose limit is in the way and until when, as router/ask.py found it. The provider's own and the hub's careful one below it are never mixed up."""
    said = []
    for r in rows:
        of = r["of"].replace("'", "’")
        what = {"google": f"Google’s limit is reached for {of}", "grok": "Grok’s free limit is reached", "hub": f"{'by an estimate, ' if r.get('guess') else ''}the hub’s safety limit is reached for {of}"}.get(
            r["what"], f"{'Grok' if 'Grok' in of else 'Google'} is refusing questions for the moment, though there is room left, and rests")
        said.append(what + until(r["until"], now))
    text = ", and ".join(said)
    return text[:1].upper() + text[1:]


SIR = r",? Sir(?=[,.;:?])"  # as an address; "Sir Demo Person" in a headline is somebody's name


def once(text: str) -> str:
    """A reply is put together from several lines, and "Sir" is said in the first that has it."""
    first = re.search(SIR, text)
    return text if not first else text[:first.end()] + re.sub(SIR, "", text[first.end():])


def sir(text: str) -> str:
    """The same for a plain fact that has no such line: "Sir" at the end of its first sentence, unless that quotes somebody."""
    end = re.search(r"(?:\w{4}|[\d%])(\.)(?=\s+[A-Z]|$)", text)
    return text if re.search(SIR, text) or not end or ": " in text[:end.start(1)] else f"{text[:end.start(1)]}, Sir{text[end.start(1):]}"


SHORT = {"can’t": "cannot", "won’t": "will not", "n’t": " not", "’re": " are", "’ve": " have", "’ll": " will", "I’m": "I am", "I’d": "I would"}


def formal(text: str) -> str:
    """The banker never shortens a word. A headline that is quoted stays as it was printed."""
    own = re.search(r"\b(?:reports|asks|word for word): ", text)
    head, rest = (text[:own.end()], text[own.end():]) if own else (text, "")
    for a, b in SHORT.items():
        head = re.sub(rf"(?<=\w){a}\b" if a[0] in "n’" else rf"\b{a}\b", b, head)
    return re.sub(r"\b([Ii]t|[Tt]hat|[Tt]here|[Hh]ere|[Ww]hat)’s\b", r"\1 is", head) + rest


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
        return "left_behind" if change < 0.05 else "beat_by" if change < index else "ahead"
    return "against" if change >= 0.05 else "with_market" if change >= index - 1 else "worse_than"


def stocks(who: str, change: float, index: Optional[float], span: str, said: str, why: str = "") -> str:
    """How the shares did, in words that fit the numbers. `said`: the time as it is spoken. `why`: what is missing, and then there is no mood."""
    if why:
        return say(who, "incomplete", why=why, dir="up" if change >= 0 else "down", p=percent(change), span=said)
    past = re.match(r"yesterday|on ", said) is not None
    first, second = say(who, mood(change, span), p=percent(change), span=said, are="You were" if past else "You’re", hold="stood" if past else "stand"), market(change, index)
    return first + (say(who, second, m=percent(index), n=percent(index).rstrip("%"), is_="was" if past else "is") if second else ".")
