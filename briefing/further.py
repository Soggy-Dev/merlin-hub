"""Going deeper: whether a sentence tells something new, or only says again what was already said. Plain word counting, so it takes no time that anybody would hear."""
import re
from typing import List, Sequence, Set

LEAST, SHARE = 2, 0.42  # new words that a new sentence has at least, and their share of all its words that say something
STOP = set("""a an the and or but nor so yet if then than that this these those there here it its he she him her his hers they them their we us our you your i me my who whom whose which what when where why how
 is are was were be been being am do does did done has have had having will would shall should can could may might must not no yes of in on at to for from by with without into onto over under about above after before
 between through during against as also too very just only even still again once more most much many few some any all both each every other another same such own sir one ones up down out off while because since until
 thus therefore however although though which means indeed actually really quite rather well often always never ever now later soon first last second next new old great good big made make makes making get got gets go goes went gone come came comes
 say says said tell told tells know known knows call called calls name named names become became becomes mean means meant give gave given take took taken put set let use used uses using""".split())
SAME_THING = {"junior": "jr", "senior": "sr", "movie": "film", "picture": "film", "motion": "film", "flick": "film", "actor": "play", "actress": "play", "star": "play", "portray": "play", "role": "play", "part": "play", "lead": "play", "character": "play", "cast": "play", "perform": "play",
              "main": "play", "title": "play", "airplane": "aircraft", "plane": "aircraft", "tumble": "fall", "collapse": "fall", "fell": "fall", "begin": "start", "began": "start", "begun": "start", "commence": "start", "launch": "start", "united": "us", "states": "us", "america": "us", "american": "us", "release": "film", "famous": "play",
              "ran": "run", "flew": "fly", "conclud": "end", "finish": "end", "final": "end", "journey": "play", "built": "build", "led": "lead", "wrote": "write", "written": "write", "held": "hold", "kept": "keep", "brought": "bring", "shown": "show", "drew": "draw", "drawn": "draw"}  # so that the same in other words still counts as the same


def _root(w: str) -> str:
    w = SAME_THING.get(w, w)
    for end in ("ingly", "edly", "ing", "ies", "ied", "ers", "ed", "er", "es", "ly", "s", "e"):
        if w.endswith(end) and len(w) - len(end) >= 3 and not w[0].isdigit():
            w = w[:-len(end)]
            break
    w = w[:-1] if len(w) > 4 and w[-1] == w[-2] else w  # "stopped", "stop"
    return SAME_THING.get(w, w)


def roots(text: str) -> List[str]:
    """The words that say something, without their endings and with one word for the same thing. A number stays as it is."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("’", "'"))
    return [_root(w) for w in re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", re.sub(r"'(?:s|re|ve|ll|d|t|m)\b", "", text)) if w not in STOP and (len(w) > 1 or w.isdigit())]


def same(sentence: str, heard: Sequence[str]) -> bool:
    """Whether it mostly repeats what was heard. New figures count like words, for they are news too."""
    known: Set[str] = {r for h in heard for r in roots(h)}
    mine = list(dict.fromkeys(roots(sentence)))
    new = [r for r in mine if r not in known]
    return len(new) < min(LEAST, max(1, len(mine))) or len(new) < SHARE * len(mine)


def fresh(text: str, heard: Sequence[str]) -> str:
    """The text without the sentences that only repeat, also those that repeat each other."""
    out: List[str] = []
    for s in re.split(r"(?<!\bMr\.)(?<!\bDr\.)(?<!\bJr\.)(?<!\bSt\.)(?<=[.!?])\s+", text.strip()):
        if s and not same(s, [*heard, *out]):
            out.append(s)
    return " ".join(out)
