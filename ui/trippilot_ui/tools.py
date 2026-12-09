"""Local versions of the TripPilot tools, for mock mode.

LocalTools runs the shared backend code (AgentCoreProject/lambda_functions/trippilot/trippilot_core) on the
seed data, with bookings, approvals and events in memory. It mirrors the split planned for the Lambda:

- call(name, **args) is the agent's door. It only reaches the Gateway tools in AGENT_TOOLS.
- approve() and simulate_disruption() are the app's trusted actions. Only the UI's buttons call them;
  the agent can't, just as it can't invoke the Lambda directly.
- get_traveler/get_flight/get_hotel/get_booking are read-only lookups for the UI panels.
"""

import re
import sys
from datetime import datetime, timezone

from .config import CORE_DIR, SEED_DIR
from .data import SeedData
from .prompts import city_for_airport

if str(CORE_DIR) not in sys.path:
    sys.path.insert(0, str(CORE_DIR))

from trippilot_core import approvals, bookings, disruption, optimizer, pricing, refunds  # noqa: E402
from trippilot_core.store import Catalog, MemoryStore  # noqa: E402

AGENT_TOOLS = ("get_traveler_profile", "search_flights", "search_hotels", "convert_currency", "optimize_itinerary",
               "hold_booking", "get_booking", "preview_refund", "confirm_booking", "cancel_booking",
               "get_disruption_event", "execute_rebooking", "search_travel_policies")
KB_DOCS = ("corporate-travel-policy.md", "fare-rules-and-baggage.md", "hotel-cancellation-policies.md",
           "disruption-and-rebooking.md", "travel-documents-and-entry.md")


def _budgets(flight_budget=0, hotel_budget=0, trip_budget=0):
    return {k: float(v) for k, v in (("flight", flight_budget), ("hotel_per_night", hotel_budget),
                                     ("trip", trip_budget)) if v}


class LocalTools:
    def __init__(self, seed: SeedData | None = None, clock=None):
        seed = seed or SeedData()
        self.flights = list(seed.flights.values())
        self.hotels = list(seed.hotels.values())
        self.catalog = Catalog(self.flights, self.hotels, list(seed.travelers.values()))
        self.store = MemoryStore()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._kb = self._load_kb()

    # The agent's door.

    def call(self, name, **args):
        if name not in AGENT_TOOLS:
            return {"error": f"unknown tool {name}"}
        return getattr(self, "_" + name)(**args)

    # Trusted app actions.

    def approve(self, booking_id, operation, flight_id="", flight_date="", manager_approved=False):
        now = self.clock()
        b = self.store.get(booking_id)
        if not b or b.get("record_type") != "booking":
            return {"error": f"booking {booking_id} not found"}
        if operation == "confirm":
            quote = approvals.confirm_quote(b)
        elif operation == "cancel":
            quote = approvals.cancel_quote(b, refunds.preview(b, "traveler_cancels", now.date()))
        elif operation == "rebook":
            plan = bookings.recovery(self.store, self.flights, booking_id)
            option = next((o for o in plan.get("options", []) if o["flight_id"] == flight_id
                           and o["date"] == str(flight_date)[:10]), None)
            if not option:
                return {"error": f"{flight_id} on {flight_date} is not a recovery option for {booking_id}"}
            quote = approvals.rebook_quote(b, plan["event"], option)
        else:
            return {"error": f"unknown operation {operation}"}
        record = approvals.create(self.store, booking_id, operation, quote, now, manager_approved=manager_approved)
        return {"approval_id": record["approval_id"], "operation": operation, "booking_id": booking_id,
                "expires_at": record["expires_at"]}

    def simulate_disruption(self, booking_id, notice="same_day"):
        b = self.store.get(booking_id)
        if not b or b.get("record_type") != "booking":
            return {"error": f"booking {booking_id} not found"}
        event = disruption.make_event(b, notice, self.clock())
        if "error" not in event:
            self.store.put(event)
        return event

    # Read-only lookups for the UI.

    def get_traveler(self, traveler_id):
        return self.catalog.traveler(traveler_id)

    def get_flight(self, flight_id):
        return self.catalog.flight(flight_id)

    def get_hotel(self, hotel_id):
        return self.catalog.hotel(hotel_id)

    def get_booking(self, booking_id):
        b = self.store.get(booking_id)
        return b if b and b.get("record_type") == "booking" else None

    # Agent tools.

    def _get_traveler_profile(self, traveler_id):
        return self.catalog.traveler(traveler_id) or {"error": f"traveler {traveler_id} not found"}

    def _convert_currency(self, amount, from_currency, to_currency):
        if not (pricing.supported(from_currency) and pricing.supported(to_currency)):
            return {"error": f"unsupported currency; supported: {', '.join(sorted(pricing.USD_PER))}"}
        return {"amount": pricing.convert(amount, from_currency, to_currency), "currency": str(to_currency).upper(),
                "indicative": True}

    def _search_flights(self, origin, destination, date, cabin="economy", passengers=1):
        out = []
        for f in self.flights:
            if f["origin"] != str(origin).upper() or f["destination"] != str(destination).upper():
                continue
            if not optimizer.operates(f, date) or cabin not in f.get("cabins", {}):
                continue
            s = optimizer.flight_summary(f, cabin, date, f["currency"])
            out.append({**s, "available": s["seats_left"] >= int(passengers)})
        out.sort(key=lambda x: (not x["available"], pricing.to_usd(x["fare"], x["currency"])))
        return {"origin": str(origin).upper(), "destination": str(destination).upper(), "date": str(date), "options": out[:6]}

    def _search_hotels(self, city_code, check_in, check_out, guests=1, max_nightly_rate=0, currency=""):
        from datetime import date as _date
        ci, co = _date.fromisoformat(check_in), _date.fromisoformat(check_out)
        nights = (co - ci).days
        if nights <= 0:
            return {"error": "check_out must be after check_in"}
        out = []
        for h in self.hotels:
            if h["city_code"] != str(city_code).upper():
                continue
            if max_nightly_rate and pricing.to_usd(h["nightly_rate"], h["currency"]) > pricing.to_usd(max_nightly_rate, currency or h["currency"]):
                continue
            s = optimizer.hotel_summary(h, ci, nights, h["currency"])
            out.append({**s, "available": s["rooms_left"] > 0})
        out.sort(key=lambda x: (not x["available"], pricing.to_usd(x["stay_total"], x["currency"])))
        return {"city_code": str(city_code).upper(), "check_in": check_in, "check_out": check_out, "options": out[:6]}

    def _optimize_itinerary(self, traveler_id, origin, destination, date, nights, city_code="", cabin="economy",
                            area="Any", flight_budget=0, hotel_budget=0, trip_budget=0,
                            require_free_cancellation=False, passengers=1):
        traveler = self.catalog.traveler(traveler_id)
        if not traveler:
            return {"error": f"traveler {traveler_id} not found"}
        return optimizer.optimize(self.flights, self.hotels, traveler, origin, destination, date, nights,
                                  city_code or city_for_airport(destination), cabin=cabin, area=area,
                                  budgets=_budgets(flight_budget, hotel_budget, trip_budget),
                                  require_free_cancellation=require_free_cancellation, passengers=passengers)

    def _hold_booking(self, traveler_id, flight_id="", flight_date="", cabin="economy", hotel_id="", check_in="",
                      check_out="", flight_budget=0, hotel_budget=0, trip_budget=0):
        return bookings.hold(self.store, self.catalog, traveler_id, flight_id, flight_date, cabin, hotel_id, check_in,
                             check_out, budgets=_budgets(flight_budget, hotel_budget, trip_budget), now=self.clock())

    def _get_booking(self, booking_id):
        return self.get_booking(booking_id) or {"error": f"booking {booking_id} not found"}

    def _preview_refund(self, booking_id, scenario="traveler_cancels", on_date=""):
        b = self.get_booking(booking_id)
        if not b:
            return {"error": f"booking {booking_id} not found"}
        return refunds.preview(b, scenario, on_date or self.clock().date())

    def _confirm_booking(self, booking_id):
        return bookings.confirm(self.store, booking_id, self.clock())

    def _cancel_booking(self, booking_id):
        return bookings.cancel(self.store, booking_id, self.clock())

    def _get_disruption_event(self, booking_id):
        return bookings.recovery(self.store, self.flights, booking_id)

    def _execute_rebooking(self, booking_id, flight_id, flight_date):
        return bookings.rebook(self.store, self.flights, booking_id, flight_id, flight_date, self.clock())

    def _search_travel_policies(self, query):
        words = {w for w in re.findall(r"[a-z]{4,}", str(query).lower())}
        scored = []
        for source, heading, text in self._kb:
            body = text.lower()
            score = sum(body.count(w) for w in words) + 3 * sum(w in heading.lower() for w in words)
            if score:
                scored.append((score, source, heading, text))
        scored.sort(key=lambda x: -x[0])
        return {"passages": [{"text": f"{h}\n{t}"[:900], "source": f"knowledge-base/{s}"} for _, s, h, t in scored[:3]],
                "note": "Mock mode searches a local copy of the Knowledge Base documents."}

    @staticmethod
    def _load_kb():
        sections = []
        for name in KB_DOCS:
            path = SEED_DIR / name
            if not path.exists():
                continue
            for block in re.split(r"\n(?=## )", path.read_text(encoding="utf-8")):
                heading, _, text = block.partition("\n")
                sections.append((name, heading.strip("# ").strip(), text.strip()))
        return sections
