"""The trip questions the chat asks before handing over to the agent. See docs/ui-spec.md, "Intake".

The traveller can answer in one message or one question at a time. extract() reads whatever it can
from a message. When the chat has just asked a specific question, it also accepts a short answer for
that field, such as "3", "yes" or "LHR".
"""

import re
from dataclasses import dataclass, field
from datetime import date

from .prompts import HOTEL_AREAS, TripRequest

FIELDS = ("traveler_id", "origin", "destination", "depart", "nights", "cabin", "flight_budget",
          "hotel_budget", "area", "refundable_flight", "free_cancellation")

LABELS = {"traveler_id": "Traveller ID", "origin": "From", "destination": "To", "depart": "Departure",
          "nights": "Nights", "cabin": "Cabin", "flight_budget": "Flight budget", "hotel_budget": "Hotel budget",
          "area": "Hotel area", "refundable_flight": "Refundable flight", "free_cancellation": "Free hotel cancellation"}

GREETING = (
    "Hi, I'm TripPilot. To plan your trip I need:\n\n"
    "1. Your traveller ID\n"
    "2. Where you're flying from and to\n"
    "3. Your departure date and the number of nights\n"
    "4. Your cabin: economy or business\n"
    "5. Your flight budget and your hotel budget per night\n"
    "6. Where you'd like to stay: city centre, business district, old town, waterfront, airport, or anywhere\n"
    "7. Whether you need a refundable flight and free hotel cancellation\n\n"
    "Answer in one message or a bit at a time, for example: *TRV-01, Dubai to London on 14 March for "
    "3 nights, economy, flight budget 1000, hotel budget 250 a night, city centre, refundable flight, "
    "free cancellation.*"
)

# City names to the airport codes used in the workshop data.
CITY_AIRPORTS = {"dubai": "DXB", "london": "LHR", "heathrow": "LHR", "paris": "CDG", "new york": "JFK",
                 "singapore": "SIN", "riyadh": "RUH", "jeddah": "JED", "doha": "DOH", "abu dhabi": "AUH",
                 "amsterdam": "AMS", "frankfurt": "FRA", "madrid": "MAD", "istanbul": "IST", "mumbai": "BOM",
                 "bombay": "BOM", "cairo": "CAI"}
KNOWN_AIRPORTS = set(CITY_AIRPORTS.values())
_NOT_AIRPORTS = {"THE", "AND", "FOR", "ANY", "YES", "TRV", "USD", "AED", "GBP", "EUR", "SAR", "SGD", "QAR",
                 "INR", "EGP", "TRY", "MAR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC", "JAN",
                 "FEB", "APR", "BUT", "NOT", "ONE", "TWO", "TEN"}

MONTHS = {m: i + 1 for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"))}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9

# After "flight budget": optional "is", "of", "max" and a currency code, then the number.
_AMOUNT = r"\s*(?:is|of|:|=|-|around|about|max(?:imum)?|under|up to)?\s*(?:[A-Za-z]{3}\s*)?(\d[\d,]*)"

_YES = re.compile(r"^\s*(y|yes|yeah|yep|sure|please|ok|okay|i do|required|needed|definitely)\b", re.I)
_NO = re.compile(r"^\s*(n|no|nope|not needed|not required|don'?t|do not|no need|not really)\b", re.I)
_NONE = re.compile(r"\b(no budget|none|no limit|unlimited|any|doesn'?t matter|no preference)\b", re.I)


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

    def handle(self, text: str, get_traveler, today: date | None = None) -> str:
        """Record what the message answers and return the next question, or a summary when complete.

        get_traveler(traveler_id) returns the stored profile or None. It may raise; the caller shows the error.
        """
        today = today or date.today()
        found = extract(text, self.asking, today)
        notes = []
        if (self.asking == "origin" and "origin" not in found and self.traveler
                and re.match(r"\s*(home|yes|same|usual|my home)", text, re.I)):
            found["origin"] = self.traveler["home_airport"]
        if "traveler_id" in found:
            traveler_id = found.pop("traveler_id")
            traveler = get_traveler(traveler_id)
            if traveler:
                self.traveler, self.answers["traveler_id"] = traveler, traveler_id
                found["traveler_id"] = traveler_id
            else:
                notes.append(f"I couldn't find traveller {traveler_id}.")
        if "depart" in found and found["depart"] < today:
            notes.append(f"{display('depart', found.pop('depart'))} has already passed.")
        if "nights" in found and not 1 <= found["nights"] <= 30:
            notes.append("The stay has to be between 1 and 30 nights.")
            found.pop("nights")
        self.answers.update(found)

        got = [f"{LABELS[f].lower()} {display(f, found[f], self.currency)}" for f in FIELDS if f in found]
        parts = []
        if got:
            parts.append("Got it: " + "; ".join(got) + ".")
        parts += notes
        todo = missing(self.answers)
        if not todo:
            self.asking = None
            parts.append("That's everything I need. I'm searching flights and hotels now.")
            return "\n\n".join(parts)
        if not got and not notes:
            parts.append("Sorry, I didn't catch that.")
        self.asking = todo[0]
        parts.append(question(todo[0], self.currency, (self.traveler or {}).get("home_airport", "")))
        return "\n\n".join(parts)

    def trip_request(self) -> TripRequest:
        return to_trip_request(self.answers, self.currency or "USD")


def question(field: str, currency: str = "", home_airport: str = "") -> str:
    cur = f" ({currency})" if currency else ""
    return {
        "traveler_id": "What's your traveller ID? It looks like TRV-01.",
        "origin": "Where are you flying from?" + (f" Your home airport is {home_airport}." if home_airport else ""),
        "destination": "Where are you flying to?",
        "depart": "What date do you want to fly? For example 14 March 2027.",
        "nights": "How many nights do you need the hotel?",
        "cabin": "Economy or business?",
        "flight_budget": f"What's your flight budget in total{cur}? Say \"no budget\" if there isn't one.",
        "hotel_budget": f"What's your hotel budget per night{cur}? Say \"no budget\" if there isn't one.",
        "area": "Where would you like to stay: city centre, business district, old town, waterfront, airport, or anywhere?",
        "refundable_flight": "Do you need a refundable flight? Yes or no.",
        "free_cancellation": "Do you need free hotel cancellation? Yes or no.",
    }[field]


def missing(answers: dict) -> list[str]:
    return [f for f in FIELDS if f not in answers]


def display(field: str, value, currency: str = "") -> str:
    if field == "depart":
        return f"{value.strftime('%a')} {value.day} {value.strftime('%b %Y')}"
    if field in ("flight_budget", "hotel_budget"):
        if not value:
            return "No budget"
        return f"{currency} {value:,.0f}".strip() + (" / night" if field == "hotel_budget" else "")
    if field in ("refundable_flight", "free_cancellation"):
        return "Yes" if value else "No"
    if field == "cabin":
        return str(value).title()
    return str(value)


def to_trip_request(answers: dict, currency: str) -> TripRequest:
    return TripRequest(origin=answers["origin"], destination=answers["destination"], depart=answers["depart"],
                       nights=answers["nights"], currency=currency, cabin=answers["cabin"],
                       flight_budget=float(answers["flight_budget"]), hotel_budget=float(answers["hotel_budget"]),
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

    m = re.search(r"\b(\d{1,2})\s*nights?\b", text, re.I)
    if m:
        found["nights"] = int(m.group(1))

    m = re.search(r"\b(economy|eco|business)\b(?!\s+(?:district|trip|meeting|travel))", text, re.I)
    if m:
        found["cabin"] = "economy" if m.group(1).lower().startswith("eco") else "business"

    v = _amount(text, (rf"flights?\s+budget{_AMOUNT}", r"budget\s+(?:for|of)\s+(?:the\s+)?flights?[^\d]{0,10}(\d[\d,]*)",
                       r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?(?:for|on)\s+(?:the\s+)?flights?\b"))
    if v is not None:
        found["flight_budget"] = v
    elif re.search(r"\bno\s+flight\s+budget\b", text, re.I):
        found["flight_budget"] = 0.0

    v = _amount(text, (rf"hotel\s+budget{_AMOUNT}", r"budget\s+(?:for|of)\s+(?:the\s+)?hotels?[^\d]{0,10}(\d[\d,]*)",
                       r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?(?:a|per|/)\s*night\b", r"(\d[\d,]*)\s*(?:[A-Za-z]{3}\s+)?for\s+(?:the\s+)?hotel\b"))
    if v is not None:
        found["hotel_budget"] = v
    elif re.search(r"\bno\s+hotel\s+budget\b", text, re.I):
        found["hotel_budget"] = 0.0

    area = _area(text)
    if area:
        found["area"] = area

    if re.search(r"\b(non[- ]?refundable|no\s+refund|(?:no|not|don'?t|doesn'?t)\b[\w\s']{0,12}\brefundable)", text, re.I):
        found["refundable_flight"] = False
    elif re.search(r"\brefundable\b", text, re.I):
        found["refundable_flight"] = True

    if re.search(r"\b(?:no|not|don'?t|doesn'?t|without)\b[\w\s']{0,12}free\s+(?:hotel\s+)?cancel", text, re.I):
        found["free_cancellation"] = False
    elif re.search(r"\bfree\s+(?:hotel\s+)?cancel", text, re.I):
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
    if field in ("flight_budget", "hotel_budget"):
        if _NONE.search(t) or _NO.match(t):
            return 0.0
        m = re.search(r"(\d[\d,]*(?:\.\d+)?)", t)
        return float(m.group(1).replace(",", "")) if m else None
    if field == "area":
        return "Any" if re.search(r"\b(any|anywhere|doesn'?t matter|no preference)\b", t, re.I) else None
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
    month = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\.?"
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


def _area(text):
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
