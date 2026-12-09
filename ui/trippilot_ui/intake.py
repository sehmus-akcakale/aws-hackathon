"""The trip questions the chat asks before handing over to the agent. See docs/ui-spec.md, "Intake".

The traveller can answer in one message or one question at a time. extract() reads whatever it can
from a message. When the chat has just asked a specific question, it also accepts a short answer for
that field, such as "3", "yes" or "LHR".
"""

import re
from dataclasses import dataclass, field
from datetime import date

from .i18n import fmt_date, t
from .prompts import HOTEL_AREAS, TripRequest

FIELDS = ("traveler_id", "origin", "destination", "depart", "nights", "cabin", "flight_budget",
          "hotel_budget", "trip_budget", "area", "refundable_flight", "free_cancellation")
BUDGET_FIELDS = ("flight_budget", "hotel_budget", "trip_budget")



def label(field: str, lang: str = "en") -> str:
    return t(f"f_{field}", lang)


def greeting(lang: str = "en") -> str:
    return t("greeting", lang)


# City names to the airport codes used in the workshop data.
CITY_AIRPORTS = {"dubai": "DXB", "london": "LHR", "heathrow": "LHR", "paris": "CDG", "new york": "JFK",
                 "singapore": "SIN", "riyadh": "RUH", "jeddah": "JED", "doha": "DOH", "abu dhabi": "AUH",
                 "amsterdam": "AMS", "frankfurt": "FRA", "madrid": "MAD", "istanbul": "IST", "mumbai": "BOM",
                 "bombay": "BOM", "cairo": "CAI",
                 # Arabic names
                 "دبي": "DXB", "لندن": "LHR", "باريس": "CDG", "نيويورك": "JFK", "سنغافورة": "SIN",
                 "الرياض": "RUH", "جدة": "JED", "الدوحة": "DOH", "أبوظبي": "AUH", "أبو ظبي": "AUH",
                 "أمستردام": "AMS", "فرانكفورت": "FRA", "مدريد": "MAD", "إسطنبول": "IST", "مومباي": "BOM",
                 "القاهرة": "CAI"}
KNOWN_AIRPORTS = set(CITY_AIRPORTS.values())
_NOT_AIRPORTS = {"THE", "AND", "FOR", "ANY", "YES", "TRV", "USD", "AED", "GBP", "EUR", "SAR", "SGD", "QAR",
                 "INR", "EGP", "TRY", "MAR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN",
                 "FEB", "APR", "BUT", "NOT", "ONE", "TWO", "TEN"}

MONTHS = {m: i + 1 for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"))}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9
MONTHS.update({m: i + 1 for i, m in enumerate(
    ("يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"))})
_MONTH_RE = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"

# After "flight budget": optional "is", "of", "max" and a currency code, then the number.
_AMOUNT = r"\s*(?:is|of|:|=|-|around|about|max(?:imum)?|under|up to)?\s*(?:[A-Za-z]{3}\s*)?(\d[\d,]*)"

_YES = re.compile(r"^\s*(y|yes|yeah|yep|sure|please|ok|okay|i do|required|needed|definitely|نعم|أجل|بالتأكيد|طبعا|طبعاً)(?:\b|$)", re.I)
_NO = re.compile(r"^\s*(n|no|nope|not needed|not required|don'?t|do not|no need|not really|لا|كلا)(?:\b|$)", re.I)
_NONE = re.compile(r"\b(no budget|none|no limit|unlimited|any|doesn'?t matter|no preference)\b|بدون ميزانية|لا توجد ميزانية|بلا ميزانية", re.I)
_ANYWHERE_AR = re.compile(r"أي مكان|لا يهم")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalise(text: str) -> str:
    """Arabic-Indic digits to ASCII, so "٣" reads as 3."""
    return text.translate(_ARABIC_DIGITS)


@dataclass
class Intake:
    """The question-and-answer state for one trip."""

    answers: dict = field(default_factory=dict)
    asking: str | None = None
    traveler: dict | None = None
    handed_off: bool = False

    @property
    def currency(self) -> str:
        return (self.traveler or {}).get("preferred_currency", "")

    @property
    def complete(self) -> bool:
        return not missing(self.answers)

    def handle(self, text: str, get_traveler, today: date | None = None, lang: str = "en") -> str:
        """Record what the message answers and return the next question, or a summary when complete.

        get_traveler(traveler_id) returns the stored profile or None. It may raise; the caller shows the error.
        """
        today = today or date.today()
        text = normalise(text)
        found = extract(text, self.asking, today)
        notes = []
        if (self.asking == "origin" and "origin" not in found and self.traveler
                and (re.match(r"\s*(home|yes|same|usual|my home)", text, re.I) or _YES.match(text))):
            found["origin"] = self.traveler["home_airport"]
        if "traveler_id" in found:
            traveler_id = found.pop("traveler_id")
            traveler = get_traveler(traveler_id)
            if traveler:
                self.traveler, self.answers["traveler_id"] = traveler, traveler_id
                found["traveler_id"] = traveler_id
            else:
                notes.append(t("traveller_not_found", lang, id=traveler_id))
        if "depart" in found and found["depart"] < today:
            notes.append(t("date_passed", lang, date=display("depart", found.pop("depart"), lang=lang)))
        if "nights" in found and not 1 <= found["nights"] <= 30:
            notes.append(t("nights_range", lang))
            found.pop("nights")
        self.answers.update(found)

        got = [f"{label(f, lang)}: {display(f, found[f], self.currency, lang)}" for f in FIELDS if f in found]
        parts = []
        if got:
            parts.append(t("got_it", lang, items="; ".join(got)))
        parts += notes
        todo = missing(self.answers)
        if not todo:
            self.asking = None
            parts.append(t("all_set", lang))
            return "\n\n".join(parts)
        if not got and not notes:
            parts.append(t("didnt_catch", lang))
        self.asking = todo[0]
        parts.append(question(todo[0], self.currency, (self.traveler or {}).get("home_airport", ""), lang))
        return "\n\n".join(parts)

    def trip_request(self) -> TripRequest:
        return to_trip_request(self.answers, self.currency or "USD")


def question(field: str, currency: str = "", home_airport: str = "", lang: str = "en") -> str:
    if field == "origin" and home_airport:
        return t("q_origin_home", lang, home=home_airport)
    if field in BUDGET_FIELDS:
        return t(f"q_{field}", lang, cur=f" ({currency})" if currency else "")
    return t(f"q_{field}", lang)


def missing(answers: dict) -> list[str]:
    return [f for f in FIELDS if f not in answers]


def display(field: str, value, currency: str = "", lang: str = "en") -> str:
    if field == "depart":
        return fmt_date(value, lang)
    if field in BUDGET_FIELDS:
        if not value:
            return t("no_budget", lang)
        return f"{currency} {value:,.0f}".strip() + (f" {t('per_night', lang)}" if field == "hotel_budget" else "")
    if field in ("refundable_flight", "free_cancellation"):
        return t("yes" if value else "no", lang)
    if field == "cabin":
        return t(f"cabin_{value}", lang)
    if field == "area":
        return t(f"area_{value}", lang)
    return str(value)


def to_trip_request(answers: dict, currency: str) -> TripRequest:
    return TripRequest(origin=answers["origin"], destination=answers["destination"], depart=answers["depart"],
                       nights=answers["nights"], currency=currency, cabin=answers["cabin"],
                       flight_budget=float(answers["flight_budget"]), hotel_budget=float(answers["hotel_budget"]),
                       trip_budget=float(answers["trip_budget"]),
                       area=answers["area"], free_cancellation=answers["free_cancellation"],
                       refundable_flight=answers["refundable_flight"])


def extract(text: str, asking: str | None = None, today: date | None = None) -> dict:
    """Fields found in one message. asking is the field the chat asked about last, if any."""
    today = today or date.today()
    found = {}

    m = re.search(r"\bTRV-?(\d{1,2})\b", text, re.I)
    if m:
        found["traveler_id"] = f"TRV-{int(m.group(1)):02d}"

    origin, destination = _route(text)
    if origin:
        found["origin"] = origin
    if destination:
        found["destination"] = destination

    d = _date(text, today)
    if d:
        found["depart"] = d

    m = re.search(r"\b(\d{1,2})\s*(?:nights?\b|ليال[يٍ]?|ليلة)", text, re.I)
    if m:
        found["nights"] = int(m.group(1))

    m = re.search(r"\b(economy|eco|business)\b(?!\s+(?:district|trip|meeting|travel))", text, re.I)
    if m:
        found["cabin"] = "economy" if m.group(1).lower().startswith("eco") else "business"
    elif re.search(r"اقتصادي", text):
        found["cabin"] = "economy"
    elif re.search(r"رجال الأعمال|درجة الأعمال", text) and "حي الأعمال" not in text.replace("درجة رجال الأعمال", ""):
        found["cabin"] = "business"

    v = _amount(text, (rf"flights?\s+budget{_AMOUNT}", r"ميزانية\s+(?:ال)?طيران\D{0,12}(\d[\d,]*)", r"budget\s+(?:for|of)\s+(?:the\s+)?flights?[^\d]{0,10}(\d[\d,]*)",
                       r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?(?:for|on)\s+(?:the\s+)?flights?\b"))
    if v is not None:
        found["flight_budget"] = v
    elif re.search(r"\bno\s+flight\s+budget\b|بدون ميزانية (?:لل|ل)طيران", text, re.I):
        found["flight_budget"] = 0.0

    v = _amount(text, (rf"hotel\s+budget{_AMOUNT}", r"ميزانية\s+(?:ال)?فندق\D{0,12}(\d[\d,]*)", r"budget\s+(?:for|of)\s+(?:the\s+)?hotels?[^\d]{0,10}(\d[\d,]*)",
                       r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?(?:a|per|/)\s*night\b", r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?for\s+(?:the\s+)?hotel\b"))
    if v is not None:
        found["hotel_budget"] = v
    elif re.search(r"\bno\s+hotel\s+budget\b|بدون ميزانية (?:لل|ل)فندق", text, re.I):
        found["hotel_budget"] = 0.0

    v = _amount(text, (rf"(?:trip|total)\s+budget{_AMOUNT}", r"budget\s+(?:for|of)\s+(?:the\s+)?(?:whole\s+)?trip[^\d]{0,10}(\d[\d,]*)",
                       r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?for\s+the\s+(?:whole\s+)?trip\b", r"ميزانية\s+(?:ال)?رحلة\D{0,12}(\d[\d,]*)"))
    if v is not None:
        found["trip_budget"] = v
    elif re.search(r"\bno\s+(?:trip|total)\s+budget\b", text, re.I):
        found["trip_budget"] = 0.0

    area = _area(text)
    if area:
        found["area"] = area

    if re.search(r"\b(non[- ]?refundable|no\s+refund|(?:no|not|don'?t|doesn'?t)\b[\w\s']{0,12}\brefundable)|غير قابلة? للاسترداد", text, re.I):
        found["refundable_flight"] = False
    elif re.search(r"\brefundable\b|قابلة? للاسترداد", text, re.I):
        found["refundable_flight"] = True

    if re.search(r"\b(?:no|not|don'?t|doesn'?t|without)\b[\w\s']{0,12}free\s+(?:hotel\s+)?cancel", text, re.I):
        found["free_cancellation"] = False
    elif re.search(r"\bfree\s+(?:hotel\s+)?cancel", text, re.I):
        found["free_cancellation"] = True
    if re.search(r"(?:بدون|لا أحتاج|لا داعي)\s+(?:إلى\s+)?(?:ال)?إلغاء", text):
        found["free_cancellation"] = False
    elif re.search(r"إلغاء مجاني", text):
        found["free_cancellation"] = True

    if asking and asking not in found:
        short = _short_answer(asking, text, today)
        if short is not None:
            found[asking] = short
    return found


def _short_answer(field, text, today):
    t = text.strip()
    if field == "traveler_id":
        m = re.fullmatch(r"(?:trv-?)?\s*(\d{1,2})", t, re.I)
        return f"TRV-{int(m.group(1)):02d}" if m else None
    if field in ("origin", "destination"):
        return _airport(t)
    if field == "nights":
        m = re.fullmatch(r"(\d{1,2})", t)
        return int(m.group(1)) if m else None
    if field in BUDGET_FIELDS:
        if _NONE.search(t) or _NO.match(t):
            return 0.0
        m = re.search(r"(\d[\d,]*(?:\.\d+)?)", t)
        return float(m.group(1).replace(",", "")) if m else None
    if field == "area":
        return "Any" if (re.search(r"\b(any|anywhere|doesn'?t matter|no preference)\b", t, re.I) or _ANYWHERE_AR.search(t)) else None
    if field in ("refundable_flight", "free_cancellation"):
        if _NO.match(t):
            return False
        if _YES.match(t):
            return True
    return None


def _airport(text):
    t = text.strip().lower()
    for city, code in CITY_AIRPORTS.items():
        if re.search(rf"\b{city}\b", t):
            return code
    m = re.fullmatch(r"([A-Za-z]{3})", text.strip())
    return m.group(1).upper() if m and m.group(1).upper() not in _NOT_AIRPORTS else None


def _place(token):
    """An airport code or city name at the start of token, if it looks like one."""
    low = token.lower()
    for city, code in CITY_AIRPORTS.items():
        if low.startswith(city) and (len(low) == len(city) or not low[len(city)].isalpha()):
            return code
    m = re.match(r"([A-Za-z]{3})\b", token)
    if not m:
        return None
    code = m.group(1)
    # Lower-case words like "the" aren't airports; accept them only if they're known codes.
    if code.upper() in _NOT_AIRPORTS or (not code.isupper() and code.upper() not in KNOWN_AIRPORTS):
        return None
    return code.upper()


def _place_before(words):
    """The place named by the last one or two words, e.g. "Abu Dhabi" or "DXB"."""
    return (_place(" ".join(words[-2:])) if len(words) > 1 else None) or (_place(words[-1]) if words else None)


def _route(text):
    origin = destination = None
    for m in re.finditer(r"\bfrom\s+(\w[\w ]*)", text, re.I):
        origin = origin or _place(m.group(1))
    for m in re.finditer(r"\bto\s+(\w[\w ]*)", text, re.I):
        destination = destination or _place(m.group(1))
    for m in re.finditer(r"(?:^|\s)من\s+(\w[\w ]*)", text):
        origin = origin or _place(m.group(1))
    for m in re.finditer(r"(?:^|\s)(?:إلى|الى)\s+(\w[\w ]*)", text):
        destination = destination or _place(m.group(1))
    # "DXB-LHR", "DXB -> LHR", "Dubai → London"
    for m in re.finditer(r"([A-Za-z]+(?: [A-Za-z]+)?)\s*(?:→|->|-)\s*([A-Za-z][\w ]*)", text):
        o, d = _place_before(m.group(1).split()), _place(m.group(2))
        if o and d:
            origin, destination = origin or o, destination or d
    if not origin:
        # "Dubai to London" or "DXB to LHR" without "from".
        for m in re.finditer(r"([A-Za-z]+(?: [A-Za-z]+)?)\s+to\s+", text):
            origin = _place_before(m.group(1).split())
            if origin:
                break
    return origin, destination


def _date(text, today):
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if m:
        return _valid(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", text)
    if m:
        return _valid(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    month = _MONTH_RE
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{month}(?:\s+(\d{{4}}))?\b", text, re.I)
    if m:
        day, mon, year = int(m.group(1)), MONTHS[m.group(2).lower()], m.group(3)
    else:
        m = re.search(rf"\b{month}\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", text, re.I)
        if not m:
            return None
        mon, day, year = MONTHS[m.group(1).lower()], int(m.group(2)), m.group(3)
    if year:
        return _valid(int(year), mon, day)
    d = _valid(today.year, mon, day)
    if d and d < today:
        d = _valid(today.year + 1, mon, day)
    return d


def _valid(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


_AREAS_AR = {"وسط المدينة": "City centre", "حي الأعمال": "Business district", "المدينة القديمة": "Old town",
             "الواجهة البحرية": "Waterfront", "المطار": "Airport"}


def _area(text):
    for name, area in _AREAS_AR.items():
        if name in text:
            return area
    t = text.lower()
    if re.search(r"\b(city cent(?:re|er)|central|centre|center|downtown)\b", t):
        return "City centre"
    for area in HOTEL_AREAS[1:]:
        if area.lower() in t:
            return area
    if re.search(r"\bstay\s+(?:anywhere|any ?where)\b|\banywhere\b", t):
        return "Any"
    return None


def _amount(text, patterns):
    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            return float(m.group(1).replace(",", ""))
    return None
