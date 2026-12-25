"""Numbers and units as a person says them: "60 Nm" is "sixty newton meters", "12.76 kg" is "about twelve point eight kilos". Only for the ear: what is on the screen keeps its exact value."""
import math
import re
from typing import Optional, Tuple

from .words import figure, whole

UNITS = {  # as it is written: one of it, more of it
    "kg": "kilo", "g": "gram", "mg": "milligram", "µg": "microgram", "lb": "pound", "lbs": "pound", "oz": "ounce", "mm": "millimeter", "cm": "centimeter", "dm": "decimeter", "m": "meter", "km": "kilometer", "µm": "micron", "um": "micron", "nm": "nanometer",
    "in": ("inch", "inches"), "ft": ("foot", "feet"), "yd": "yard", "mi": "mile", "mph": ("mile an hour", "miles an hour"), "km/h": ("kilometer an hour", "kilometers an hour"), "kph": ("kilometer an hour", "kilometers an hour"), "kt": "knot", "kts": "knot",
    "Nm": "newton meter", "N·m": "newton meter", "N⋅m": "newton meter", "N-m": "newton meter", "kNm": "kilonewton meter", "NM": "nautical mile", "nmi": "nautical mile", "N": "newton", "kN": "kilonewton", "lbf": ("pound of force", "pounds of force"),
    "Pa": "pascal", "kPa": "kilopascal", "MPa": "megapascal", "GPa": "gigapascal", "psi": ("P S I", "P S I"), "bar": ("bar", "bar"), "hPa": "hectopascal", "W": "watt", "kW": "kilowatt", "MW": "megawatt", "GW": "gigawatt", "Wh": "watt hour", "kWh": "kilowatt hour", "MWh": "megawatt hour",
    "V": "volt", "mV": "millivolt", "kV": "kilovolt", "KV": ("K V", "K V"), "A": "amp", "mA": "milliamp", "Ah": "amp hour", "mAh": "milliamp hour", "Ω": "ohm", "kΩ": "kilo-ohm", "Hz": ("hertz", "hertz"), "kHz": ("kilohertz", "kilohertz"), "MHz": ("megahertz", "megahertz"), "GHz": ("gigahertz", "gigahertz"),
    "rpm": ("revolution per minute", "revolutions per minute"), "RPM": ("revolution per minute", "revolutions per minute"), "J": "joule", "kJ": "kilojoule", "MJ": "megajoule", "kcal": "kilocalorie", "cal": "calorie", "L": "liter", "l": "liter", "ml": "milliliter", "mL": "milliliter", "gal": "gallon",
    "s": "second", "sec": "second", "ms": "millisecond", "µs": "microsecond", "ns": "nanosecond", "min": "minute", "h": "hour", "hr": "hour", "hrs": "hour", "°": "degree", "deg": "degree", "°C": ("degree Celsius", "degrees Celsius"), "°F": "degree", "dB": "decibel", "px": "pixel",
    "KB": "kilobyte", "kB": "kilobyte", "MB": "megabyte", "GB": "gigabyte", "TB": "terabyte", "%": ("percent", "percent"),
}
SQUARE = {"²": "square", "^2": "square", "2": "square", "³": "cubic", "^3": "cubic", "3": "cubic"}
LENGTHS = ("mm", "cm", "dm", "m", "km", "in", "ft", "yd", "mi", "µm", "um", "s")
_one = "|".join(sorted((re.escape(u) for u in UNITS if u != "km/h"), key=len, reverse=True))
UNIT = rf"(?:km/h|(?:{_one})(?:(?<=[mnti])(?:[²³]|\^[23]|[23]))?(?:/(?:{_one})(?:(?<=[mntis])(?:[²³]|\^[23]|[23]))?)?)(?![\w²³°/^])"
NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
BEFORE = r"(?<![\w.,:$€£/^#])(?<![\w][-–])"
TORQUE = r"torques?|motors?|servos?|wrench|tighten\w*|bolts?|screws?|shafts?|engines?|gears?|moments?|newtons?|crank\w*|propellers?"
LIGHT = r"light|waves?|wavelengths?|lasers?|chips?|process\w*|transistors?|silicon|infrared|ultraviolet|uv|coatings?|wafers?|nodes?|semiconductors?|photons?|blue|red|green|violet|optical|visible|virus\w*|dna|atoms?|molecules?|film"
SEA = r"range|sail\w*|ships?|boats?|offshore|coast\w*|airports?|nautical|flight|flew|fly|flies|route|leg|naval|navy|island"
ROUGH = r"\b(?:about|around|roughly|nearly|almost|some|approximately|over|under|than|least|most|exactly|precisely|to|by|between|and|minus|plus)\s*$"
SMALL = r"(?:of|in|at|and|or|is|are|was|were|on|for|with|to|from|per|by|when|while|but|which|that|as|than|if|so|because|over|under|each|the|a|an|it|its|before|after|up|down|has|have|had)\b"
KEPT = 3  # digits that are still heard: 12.76 becomes 12.8, 4.25 stays


def rounded(raw: str) -> Tuple[float, bool]:
    """(the number to say, whether it had to be rounded)"""
    x = float(raw.replace(",", ""))
    if not x or "." not in raw and x < 10_000:
        return x, False
    keep = KEPT if x >= 1 else 2
    y = round(x, keep - 1 - math.floor(math.log10(x)))
    return y, not math.isclose(x, y, rel_tol=1e-9)


def meant(unit: str, t: str, at: int) -> str:
    """What "nm" stands for: the nearest telling word in its sentence decides, and without one the way it is written."""
    if unit.lower() != "nm":
        return unit
    start, end = max((m.end() for m in re.finditer(r"[.!?]\s", t[:at])), default=0), next((at + m.start() for m in re.finditer(r"[.!?](?:\s|$)", t[at:])), len(t))
    near = min(((abs(start + m.start() - at), what) for what, words in (("Nm", TORQUE), ("nm", LIGHT), ("NM", SEA)) for m in re.finditer(rf"\b(?:{words})\b", t[start:end], re.I)), default=None)
    return near[1] if near and not (unit == "Nm" and near[1] == "NM") else unit


def _name(unit: str, many: bool) -> str:
    if unit in UNITS:
        one = UNITS[unit]
        return (one[1] if many else one[0]) if isinstance(one, tuple) else one + ("s" if many else "")
    base = next((unit[:-len(p)] for p in ("^2", "^3", "²", "³", "2", "3") if unit.endswith(p) and unit[:-len(p)] in LENGTHS), "")
    if not base:
        return unit
    if base == "s":
        return "second squared" if not many else "seconds squared"
    return f"{SQUARE[unit[len(base):]]} {_name(base, many)}"


def name(unit: str, many: bool) -> str:
    if unit in UNITS or "/" not in unit:
        return _name(unit, many)
    top, _, under = unit.partition("/")
    return f"{_name(top, many)} per {_name(under, False)}"


def _measure(m: re.Match) -> str:
    t, sign, first, second, unit = m.string, m["sign"] or "", m["a"], m["b"], m["unit"]
    after = t[m.end():]
    if unit == "in" and re.match(r"\s+\w", after) and not re.match(r"\s+(?:wide|long|tall|thick|deep|high|across|props?|propellers?|diameter|screens?)\b", after):
        return m[0]  # "28 in December"
    if unit in ("A", "s", "h", "l", "m", "g") and m["gap"] == "" and len(first) > 3 or unit == "A" and re.match(r"\s+(?:students?|grades?)\b", after):
        return m[0]
    if "/" not in unit:
        unit = meant(unit, t, m.start("unit"))
    else:
        top, _, under = unit.partition("/")
        unit = unit if unit in UNITS else f"{meant(top, t, m.start('unit'))}/{under}"
    before = t[:m.start()]
    say = (lambda raw: (float(raw.replace(",", "")), False)) if re.search(r"\b(?:exactly|precisely)\s$", before, re.I) else rounded
    (x, cut), more = say(first), say(second) if second else None
    thing = re.search(r"\b(?:an?|the|each|every|this|that|its|our|your|one)\s$", before, re.I) and re.match(rf"[\s-]+(?!{SMALL})[A-Za-z]", after)  # "a 3 nm process"
    many = not thing and (more[0] if more else x) != 1
    said = {"-": "minus ", "−": "minus ", "–": "minus ", "+": "plus ", "±": "plus or minus "}.get(sign, "") + figure(x) + (f" to {figure(more[0])}" if more else "")
    rough = "about " if (cut or more and more[1]) and not thing and not sign and not re.search(ROUGH, before, re.I) and not re.search(r"\b(?:an?|the)\s$", before) else ""
    return f"{rough}{said} {name(unit, bool(many))}" + ("." if m["dot"] and re.match(r"\s*$|\s+[A-Z“\"]", after) else "")


def units(t: str) -> str:
    t = re.sub(r"(?<=\d)\s*[x×]\s*(?=\d)", " by ", t)
    t = re.sub(r"(\d)\s*[-–]?\s*(?:\"|″|”(?=\s+(?:wide|long|props?|screen)))", r"\1 in", t) if re.search(r"\d\s?(?:″|\"\s+(?:wide|long|props?|screens?))", t) else t
    return re.sub(rf"{BEFORE}(?P<sign>[-−–+±])?(?P<a>{NUM})(?:\s?(?:-|–|—|\bto\b)\s?(?P<b>{NUM}))?(?P<gap>[\s\u00a0\u202f-]?)(?P<unit>{UNIT})(?P<dot>(?<=in)\.|(?<=ft)\.|(?<=lbs)\.|(?<=oz)\.|(?<=min)\.|(?<=sec)\.)?", _measure, t)


def numbers(t: str) -> str:
    """Every number that is left, in words. What is part of a name, a version or a code stays as it is."""
    t = re.sub(r"(?<![\w.,/])(\d+)/(\d+)(?![\w/]|[.,]\d)", lambda m: {"1/2": "one half", "1/3": "one third", "2/3": "two thirds", "1/4": "one quarter", "3/4": "three quarters", "24/7": "around the clock"}.get(m[0], m[0]), t)
    t = re.sub(r"(?<![\w.,:])(\d{1,3}):(\d{1,3})(?![\w:]|[.,]\d)", lambda m: f"{whole(int(m[1]))} to {whole(int(m[2]))}", t)
    t = re.sub(rf"(?<![\w.,:$/-])({NUM})[-–]({NUM})(?![\w/-]|[.,:]\d)", lambda m: f"{m[1]} to {m[2]}" if float(m[2].replace(",", "")) > float(m[1].replace(",", "")) else m[0], t)
    t = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)[eE]([+-]?\d{1,2})(?!\w)", lambda m: f"{float(m[0]):.12f}".rstrip("0").rstrip("."), t)

    def one(m: re.Match) -> str:
        raw: Optional[str] = m[2]
        minus = "minus " if m[1] else ""
        if "." not in raw and "," not in raw and (raw[0] == "0" and len(raw) > 1 or len(raw) > 7):
            return minus + " ".join(whole(int(c)) for c in raw)  # an identifier, not an amount
        if len(raw.partition(".")[2]) > 2 or float(raw.replace(",", "")) >= 1_000_000:
            x, cut = rounded(raw)
            return ("about " if cut and not minus and not re.search(ROUGH, m.string[:m.start()], re.I) else "") + minus + figure(x)
        return minus + figure(float(raw.replace(",", "")), len(raw.partition(".")[2]))
    return re.sub(rf"(?<![\w.,:$€£/#^-])(?:(?<=\s)|(?<![-−–]))([-−–])?({NUM})(?![\w°²³/^]|[.,:]\d|-\d)", one, t)
