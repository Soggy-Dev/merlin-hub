"""Well-known facts that the model on this computer may answer: capitals and famous dates. It is right about all of these when asked, but it is just as sure of itself when it is wrong
("the battle of Mohács, 1849"), so it only answers what stands here, and its answer is only said when it agrees with this list. Everything else is asked of Gemini."""
import re
import unicodedata
from typing import Dict, List, NamedTuple, Optional, Tuple

CAPITALS: Dict[str, str] = {k: v for k, v in (x.split(":") for x in (
    "afghanistan:kabul|albania:tirana|algeria:algiers|argentina:buenos aires|armenia:yerevan|australia:canberra|austria:vienna|azerbaijan:baku|bangladesh:dhaka|belarus:minsk|belgium:brussels|bhutan:thimphu|brazil:brasilia|bulgaria:sofia|cambodia:phnom penh|cameroon:yaounde|canada:ottawa|chad:n'djamena|"
    "chile:santiago|china:beijing|colombia:bogota|croatia:zagreb|cuba:havana|cyprus:nicosia|denmark:copenhagen|ecuador:quito|egypt:cairo|eritrea:asmara|estonia:tallinn|ethiopia:addis ababa|fiji:suva|finland:helsinki|france:paris|gabon:libreville|germany:berlin|ghana:accra|greece:athens|guatemala:guatemala city|"
    "haiti:port-au-prince|honduras:tegucigalpa|hungary:budapest|iceland:reykjavik|india:new delhi|iran:tehran|iraq:baghdad|ireland:dublin|italy:rome|jamaica:kingston|japan:tokyo|jordan:amman|kazakhstan:astana|kenya:nairobi|kyrgyzstan:bishkek|laos:vientiane|latvia:riga|lebanon:beirut|liberia:monrovia|libya:tripoli|"
    "lithuania:vilnius|madagascar:antananarivo|malawi:lilongwe|malaysia:kuala lumpur|mali:bamako|malta:valletta|mexico:mexico city|moldova:chisinau|mongolia:ulaanbaatar|morocco:rabat|mozambique:maputo|namibia:windhoek|nepal:kathmandu|new zealand:wellington|nicaragua:managua|niger:niamey|nigeria:abuja|norway:oslo|"
    "oman:muscat|pakistan:islamabad|panama:panama city|paraguay:asuncion|peru:lima|philippines:manila|poland:warsaw|portugal:lisbon|qatar:doha|romania:bucharest|rwanda:kigali|senegal:dakar|serbia:belgrade|slovakia:bratislava|slovenia:ljubljana|somalia:mogadishu|spain:madrid|sweden:stockholm|tajikistan:dushanbe|"
    "thailand:bangkok|tunisia:tunis|turkey:ankara|uganda:kampala|ukraine:kyiv|uruguay:montevideo|uzbekistan:tashkent|vietnam:hanoi|zambia:lusaka|zimbabwe:harare|california:sacramento|texas:austin|florida:tallahassee|illinois:springfield|kentucky:frankfort|vermont:montpelier|south dakota:pierre|missouri:jefferson city").split("|"))}
WWI, WWII = r"(?:world war (?:one|1|i)|the first world war|the great war)", r"(?:world war (?:two|2|ii)|the second world war)"
BEGIN, END, HAPPEN = r" (?:start|begin|break out)", r" (?:end|finish)", r"(?: (?:happen|take place|occur))?"
# what was asked, without "when did" and the like: day, month, year. 0 where only the year is certain enough
DATES: List[Tuple[str, int, int, int]] = [
    (r"the berlin wall (?:fall|come down|fell|opened|open)", 9, 11, 1989), (rf"{WWI}{BEGIN}", 28, 7, 1914), (rf"{WWI}{END}", 11, 11, 1918), (rf"{WWII}{BEGIN}", 1, 9, 1939), (rf"{WWII}{END}", 0, 0, 1945),
    (r"the titanic (?:sink|sank|go down)", 15, 4, 1912), (r"the (?:first )?(?:moon landing|landing on the moon)", 20, 7, 1969), (r"(?:we|people|humans?|men|man|neil armstrong|apollo (?:11|eleven)) (?:first )?land on the moon", 20, 7, 1969),
    (rf"the french revolution(?:{BEGIN})?", 0, 0, 1789), (rf"the american civil war{BEGIN}", 12, 4, 1861), (rf"the american civil war{END}", 0, 0, 1865), (r"the declaration of independence signed", 0, 0, 1776), (r"columbus (?:reach|discover|arrive in|land in) (?:america|the americas)", 12, 10, 1492),
    (rf"the battle of hastings{HAPPEN}", 14, 10, 1066), (r"the soviet union (?:collapse|fall|end|dissolved|dissolve|break up)", 0, 12, 1991), (r"(?:president |john f\.? )?kennedy (?:assassinated|shot|killed)", 22, 11, 1963), (rf"(?:the )?chernobyl(?: disaster| accident| explosion)?(?:{HAPPEN}| explode)", 26, 4, 1986),
    (rf"(?:the attack on )?pearl harbou?r(?: attacked| bombed|{HAPPEN})", 7, 12, 1941), (r"the magna carta (?:signed|sealed)", 15, 6, 1215), (rf"the great fire of london{HAPPEN}", 0, 9, 1666), (rf"the battle of waterloo{HAPPEN}", 18, 6, 1815),
    (rf"the challenger (?:disaster|accident|explosion){HAPPEN}", 28, 1, 1986), (rf"the russian revolution{HAPPEN}", 0, 0, 1917), (r"india (?:become|became|gain|get) independen(?:t|ce)", 15, 8, 1947), (rf"the battle of gettysburg{HAPPEN}", 0, 7, 1863), (r"(?:president |abraham )?lincoln (?:assassinated|shot|killed)", 0, 4, 1865),
    (r"the fall of constantinople", 29, 5, 1453), (r"constantinople fall", 29, 5, 1453), (rf"the hindenburg(?: disaster)?(?:{HAPPEN}| crash| burn)", 6, 5, 1937), (r"the eiffel tower (?:built|completed|finished)", 0, 0, 1889)]
MONTHS = "january february march april may june july august september october november december".split()
ASK = "Answer in one short sentence of at most 14 words that holds only the fact that was asked. Name the place asked about. If you are not certain, reply with the single word LOOKUP."
PLACE, TIME = "Say only which city it is, without a year or anything else about it.", "Write the year in digits."  # asked for a year, it adds one to a city too


class Fact(NamedTuple):
    """What the answer must agree with."""
    capital: str = ""
    day: int = 0
    month: int = 0
    year: int = 0


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower().replace("’", "'")) if not unicodedata.combining(c))


def fact(question: str) -> Optional[Fact]:
    """The well-known fact that is asked for, or None."""
    t = re.sub(r"[?!.,]+", "", re.sub(r"^\W*(?:so|and|please|tell me|do you know)\s+", "", plain(question))).strip()
    if m := re.search(r"^(?:what(?:'s| is)|which city is|name) the capital(?: city)? of (?:the )?([a-z ]+)$|^what(?:'s| is) ([a-z ]+)'s capital(?: city)?$", t):
        return Fact(capital=c) if (c := CAPITALS.get(m[1] or m[2])) else None
    if m := re.search(r"^(?:when|(?:in )?(?:what|which) year|on what (?:day|date)|what (?:day|date)) (?:did|was|were|is) (.+)$", t):
        for words, *day in DATES:
            if re.fullmatch(words, m[1]) or re.fullmatch(words, f"the {m[1]}"):
                return Fact("", *day)
    return None


def agrees(said: str, f: Fact) -> bool:
    """Whether this short answer holds the fact and nothing that contradicts it."""
    t = plain(said)
    if len(t.split()) > 22 or len(re.findall(r"[.!?](?:\s|$)", t)) > 1:
        return False
    if f.capital:
        return bool(re.search(rf"\b{re.escape(f.capital)}\b", t)) and not re.search(r"\d|\bnot\b", t)
    numbers = [int(n) for n in re.findall(r"\d+", re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", t))]
    named = [n + 1 for n, m in enumerate(MONTHS) if re.search(rf"\b{m}\b", t)]
    return numbers.count(f.year) == 1 and all(m == f.month for m in named) and all(n == f.year or (n == f.day and named) for n in numbers)
