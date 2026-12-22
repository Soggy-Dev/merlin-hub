"""Dates, times, years and money as a person says them. The voice would read "December 22" as "twenty two" and "$5" as "dollar five"."""
import re

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
ODD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
MONTH = r"\b(Jan(?:uary|\.)?|Feb(?:ruary|\.)?|Mar(?:ch|\.)?|Apr(?:il|\.)?|May|June?|July?|Aug(?:ust|\.)?|Sept?(?:ember|\.)?|Oct(?:ober|\.)?|Nov(?:ember|\.)?|Dec(?:ember|\.)?)"
DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Tues": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Thur": "Thursday", "Thurs": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}
MANY = r"(?:people|dollars|euros|pounds|miles|feet|metres|meters|kilomet\w+|acres|jobs|homes|houses|units|troops|soldiers|workers|employees|deaths|cases|flights|drones|cars|vehicles|points|megawatts|calories|times|hours|days|more|percent)\b"


def two(n: int) -> str:
    return ONES[n] if n < 20 else TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")


def ordinal(n: int) -> str:
    """22: twenty-second."""
    head, dash, last = two(n).rpartition("-")
    return head + dash + (ODD.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))


def year(n: int) -> str:
    if 2000 <= n < 2010:
        return "two thousand" + (f" and {ONES[n - 2000]}" if n > 2000 else "")
    rest = n % 100
    return f"{two(n // 100)} {'hundred' if not rest else f'oh {ONES[rest]}' if rest < 10 else two(rest)}"


def clock(h: int, m: int, half: str = "") -> str:
    """9, 30, "a": half past nine in the morning."""
    if half:
        h = h % 12 + (12 if half == "p" else 0)
    if m == 0 and h in (0, 12) and half:
        return "noon" if h else "midnight"
    part = "" if not half else " in the morning" if h < 12 else " in the afternoon" if h < 18 else " in the evening" if h < 21 else " at night"
    if not half and (h > 12 or h == 0):
        return f"{two(h)} {'hundred' if not m else f'oh {ONES[m]}' if m < 10 else two(m)}"
    hour = lambda x: two((x - 1) % 12 + 1)  # noqa: E731
    said = {0: hour(h) if half else f"{hour(h)} o’clock", 15: f"quarter past {hour(h)}", 30: f"half past {hour(h)}", 45: f"quarter to {hour(h + 1)}"}.get(m)
    return (said or f"{hour(h)} {f'oh {ONES[m]}' if m < 10 else two(m)}") + part


def _date(month: str, day: int, y: str = "") -> str:
    return f"{next(m for m in MONTHS if m.startswith(month[:3]))} the {ordinal(day)}" + (f", {year(int(y))}" if y else "")


def _time(m) -> str:
    h, mins, half = int(m[1]), int(m[2] or 0), (m[3] or "").lower()
    if h > (12 if half else 23) or mins > 59 or (half and h == 0):
        return m[0]
    return clock(h, mins, half) + ("." if m[0].endswith(".") and re.match(r"\s*$|\s+[A-Z“\"]", m.string[m.end():]) else "")


def _money(m) -> str:
    whole, cents, scale = m[2], m[3] or "", m[4]
    minus = "minus " if m[1] else ""
    if scale:
        name = {"k": "thousand", "m": "million", "b": "billion", "t": "trillion"}[scale.strip()[0].lower()]
        return f"{minus}{whole}{cents} {name} dollars"
    c = int((cents[1:] + "0")[:2]) if cents else 0
    many = int(whole.replace(",", ""))
    parts = ([f"{whole} dollar{'' if many == 1 else 's'}"] if many or not c else []) + ([f"{c} cent{'' if c == 1 else 's'}"] if c else [])
    return minus + " and ".join(parts)


def aloud(t: str) -> str:
    t = re.sub(r"\b(20\d\d|19\d\d)-(0[1-9]|1[0-2])-([0-2]\d|3[01])\b", lambda m: _date(MONTHS[int(m[2]) - 1], int(m[3]) or 1, m[1]), t)
    t = re.sub(MONTH + r" ([0-2]?\d|3[01])(?:st|nd|rd|th)?(?:,? ((?:19|20)\d\d))?(?![\d%]|[:.,]\d)", lambda m: _date(m[1], int(m[2]), m[3] or "") if int(m[2]) else m[0], t)
    t = re.sub(r"\b([0-2]?\d|3[01])(?:st|nd|rd|th)? (?:of )?" + MONTH + r"(?: ((?:19|20)\d\d))?\b(?! \d)", lambda m: _date(m[2], int(m[1]), m[3] or "") if int(m[1]) and m[2] != "May" and m[2] != "Mar" else m[0], t)
    t = re.sub(r"\b(Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)\b\.?(?=,? (?:%s|at\b))" % "|".join(MONTHS), lambda m: DAYS[m[1]], t)
    t = re.sub(r"(?<![\d:.$])\b(\d{1,2})(?::(\d\d))?\s?([AaPp])\.?[Mm]\b\.?", _time, t)
    t = re.sub(r"(?<![\d:.$])\b(\d{1,2}):(\d\d)()\b(?![:\d])", _time, t)
    t = re.sub(r"((?:(?<=\s)|^)[-−–])?\$\s?(\d[\d,]*)(\.\d+)?(\s?(?:[KMBT]\b|thousand\b|million\b|billion\b|trillion\b))?", lambda m: _money(m) if not m[2].endswith(",") else _money(re.match(r"()(\d[\d,]*\d|\d)()()", m[2])) + ",", t)
    t = re.sub(r"(?<=\d)\s?%", " percent", t)
    t = re.sub(r"(?:(?<=\s)|^)\+(?=\d)", "plus ", t)
    t = re.sub(r"#(?=\d)", "number ", t)
    t = re.sub(r"(?<![\d$.,:/-])\b(19|20)(\d)0s\b", lambda m: f"{two(int(m[1]))} {TENS[int(m[2])][:-1]}ies" if m[2] not in "01" else m[0], t)
    return re.sub(r"(?<![\d$.,:/#-])\b((?:19|20)\d\d)\b(?![\d%]|[.,:/]\d| " + MANY + ")", lambda m: year(int(m[1])), t)
