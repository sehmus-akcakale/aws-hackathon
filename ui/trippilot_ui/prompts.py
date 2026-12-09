"""Messages the UI sends to the agent, and what it reads back from the replies."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

CONFIRM_MESSAGE = "Yes, please confirm this booking"


# Messages the app's buttons send to the agent. They name the booking so the real agent can act on them.
def confirm_message(booking_id):
    return f"I approved booking {booking_id} in the TripPilot app. Yes, please confirm this booking."


def hold_option_message(label):
    return f"Hold the {label} option from the comparison."


def disruption_message(booking_id):
    return (f"SIMULATED EVENT: the airline cancelled the flight on my booking {booking_id}. "
            "What are my options? Check the policy, try to keep my hotel, and show the net additional expense.")


def rebook_message(booking_id, flight_id, flight_date):
    return (f"I approved the replacement in the TripPilot app. Please rebook {booking_id} onto "
            f"{flight_id} on {flight_date}.")

# hold_booking creates IDs like BK-1A2B3C4D (uuid4 hex, upper case).
BOOKING_ID_RE = re.compile(r"\bBK-[0-9A-F]{8}\b")

_TRAVELLER_LINE_RE = re.compile(r"^Traveller ID: [^\n]*\.\n", re.IGNORECASE)

HOTEL_AREAS = ("Any", "City centre", "Business district", "Old town", "Waterfront", "Airport")

# Airport code to IATA city code, for airports whose hotels are listed under a different code.
AIRPORT_CITY = {"LHR": "LON", "LGW": "LON", "STN": "LON", "JFK": "NYC", "EWR": "NYC", "CDG": "PAR",
                "ORY": "PAR", "AMS": "AMS", "FRA": "FRA", "MAD": "MAD", "IST": "IST", "SIN": "SIN"}


def city_for_airport(code: str) -> str:
    code = code.strip().upper()
    return AIRPORT_CITY.get(code, code)


def with_traveller(prompt: str, traveler_id: str, lang: str = "en") -> str:
    """The agent only uses actor_id for memory, so the model is told the traveller in the prompt."""
    language = " Reply in Arabic." if lang == "ar" else ""
    return f"Traveller ID: {traveler_id}.{language}\n{prompt}"


def strip_traveller(prompt: str) -> str:
    return _TRAVELLER_LINE_RE.sub("", prompt, count=1)


def find_booking_ids(text: str) -> list[str]:
    return BOOKING_ID_RE.findall(text or "")


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    depart: date
    nights: int
    currency: str
    cabin: str = "economy"
    flight_budget: float = 0.0
    hotel_budget: float = 0.0
    trip_budget: float = 0.0
    area: str = "Any"
    free_cancellation: bool = False
    refundable_flight: bool = False

    @property
    def check_out(self) -> date:
        return self.depart + timedelta(days=self.nights)


def trip_request_text(req: TripRequest) -> str:
    """The trip form as one plain-language request, in the style of the setup.sh examples."""
    origin, destination = req.origin.strip().upper(), req.destination.strip().upper()
    city = city_for_airport(destination)
    area = "" if req.area == "Any" else f" ({req.area})"
    parts = [
        f"Find me {'a business' if req.cabin == 'business' else 'an economy'} flight from {origin} to {destination} on {req.depart.isoformat()}"
        f" and a hotel in {city}{area} for {req.nights} night{'s' if req.nights != 1 else ''},"
        f" checking in {req.depart.isoformat()} and checking out {req.check_out.isoformat()}."
    ]
    if req.flight_budget > 0:
        parts.append(f"My flight budget is {req.currency} {req.flight_budget:,.0f} in total.")
    if req.hotel_budget > 0:
        parts.append(f"My hotel budget is {req.currency} {req.hotel_budget:,.0f} per night.")
    if req.trip_budget > 0:
        parts.append(f"My total trip budget is {req.currency} {req.trip_budget:,.0f}.")
    if req.refundable_flight:
        parts.append("I want a refundable flight.")
    if req.free_cancellation:
        parts.append("I want free hotel cancellation.")
    parts.append(f"Compare the cheapest, balanced and flexible options and show prices in {req.currency}.")
    return " ".join(parts)
