"""Mock agent for building the UI before TripPilotAgent is deployed.

It answers from the seed data with the same rates, sorting and booking shape as the Lambda tools in
AgentCoreProject/lambda_functions/trippilot/handler.py. It understands four kinds of message: a trip
request ("from DXB to LHR on 2027-03-14 ... for 3 nights"), a request to hold, a question about
cancellation or refunds, and an explicit confirmation ("Yes, please confirm this booking").
"""

import re
import uuid
from datetime import date, datetime, timedelta, timezone

from .data import SeedData
from .prompts import HOTEL_AREAS, city_for_airport, strip_traveller

# Indicative USD value of one unit of each currency. Same table as the Lambda tools.
USD_PER = {"USD": 1.0, "AED": 0.2723, "SAR": 0.2667, "QAR": 0.2747, "GBP": 1.27, "EUR": 1.08,
           "SGD": 0.74, "INR": 0.012, "EGP": 0.0205, "TRY": 0.031}


def convert(amount, from_currency, to_currency):
    usd = float(amount) * USD_PER.get(str(from_currency).upper(), 1.0)
    return round(usd / USD_PER.get(str(to_currency).upper(), 1.0), 2)


def money(amount, currency):
    return f"{currency} {float(amount):,.2f}"


def day_month(d: date):
    return f"{d.day} {d.strftime('%B')}"


def _minutes(n):
    return f"{n // 60}h {n % 60:02d}m"


class MockAgent:
    def __init__(self, data: SeedData):
        self.data = data
        self._sessions = {}

    def send(self, prompt: str, traveler_id: str, session_id: str) -> str:
        state = self._sessions.setdefault(session_id, {})
        traveler = self.data.get_traveler(traveler_id)
        if not traveler:
            return f"I couldn't find traveller {traveler_id}."
        text = strip_traveller(prompt)
        t = text.lower()
        if re.search(r"\byes\b", t) and re.search(r"\b(confirm|book)", t):
            return self._confirm(state)
        if re.search(r"\bhold\b", t):
            return self._hold(state, traveler, t)
        if re.search(r"\bfrom\s+[a-z]{3}\s+to\s+[a-z]{3}\b", t):
            return self._search(state, traveler, text)
        if re.search(r"cancel|refund|change|policy|polic", t):
            return self._explain(state)
        return ("Mock mode understands a trip request (use the trip form), \"Hold the recommended "
                "options\", a question about cancellation, and \"Yes, please confirm this booking\".")

    # Steps 1 to 3: profile, flights and hotels.

    def _search(self, state, traveler, text):
        req = _parse_request(text, traveler)
        cur = traveler["preferred_currency"]
        if req["depart"] is None:
            return "Which date do you want to fly? Please give it as YYYY-MM-DD."
        flights = self._flights(req, traveler)
        hotels = self._hotels(req, traveler)
        state["request"], state["flights"], state["hotels"] = req, flights, hotels

        policy = {"economy": "economy on every flight",
                  "business_over_6h": "business allowed on flights over 6 hours"}.get(
            traveler["cabin_policy"], traveler["cabin_policy"])
        out = [f"**Your profile ({traveler['traveler_id']}, {traveler['name']})**: home airport "
               f"{traveler['home_airport']}, prices in {cur}, cabin policy {policy}, company hotel cap "
               f"{money(traveler['hotel_cap_per_night'], cur)} a night, {traveler['seat_preference']} seat, "
               f"{traveler['loyalty']}."]

        d = req["depart"]
        out.append(f"\n**Flights {req['origin']} → {req['destination']} on {d.strftime('%A')} {d.isoformat()}, {req['cabin']}**")
        if flights:
            out.append(f"\n| Flight | Departs | Arrives | Duration | Stops | Fare | ≈ {cur} (indicative) | Fare terms | Bags | Policy | Budget |")
            out.append("| - | - | - | - | - | - | - | - | - | - | - |")
            for f in flights:
                terms = ("Refundable, free changes" if f["refundable"]
                         else f"Non-refundable, change fee {money(f['change_fee'], f['currency'])}")
                if not f["available"]:
                    terms = "Sold out"
                out.append(f"| {f['flight_number']} ({f['airline']}) | {f['depart']} | {f['arrive']}"
                           f"{' +1' if f['arrive_next_day'] else ''} | {_minutes(f['duration_min'])} | "
                           f"{'Non-stop' if f['stops'] == 0 else f['stops']} | {money(f['fare'], f['currency'])} | "
                           f"{money(f['converted'], cur)} | {terms} | {f['baggage_kg']} kg | "
                           f"{'Within' if f['within_policy'] else 'Needs approval'} | "
                           f"{_budget(f['converted'], req['flight_budget'])} |")
        else:
            out.append("\nNo flights operate on that route and day.")

        out.append(f"\n**Hotels in {req['city']}{'' if req['area'] == 'Any' else ', ' + req['area']}, "
                   f"{req['nights']} nights from {d.isoformat()}**")
        if hotels:
            out.append(f"\n| Hotel | Area | Stars | Per night | ≈ {cur} / night | Stay total | Company cap | Budget | Cancellation |")
            out.append("| - | - | - | - | - | - | - | - | - |")
            for h in hotels:
                cancel = (f"Free until {day_month(h['free_until'])}" if h["free_until"] else "Non-refundable")
                out.append(f"| {h['name']} | {h['area']} | {h['stars']}★ | {money(h['nightly_rate'], h['currency'])} | "
                           f"{money(h['nightly_converted'], cur)} | {money(h['total_converted'], cur)} | "
                           f"{'Within' if h['within_cap'] else 'Above cap'} | "
                           f"{_budget(h['nightly_converted'], req['hotel_budget'])} | {cancel} |")
        else:
            out.append("\nNo hotels match those filters.")

        f, h = _recommend_flight(flights, req), _recommend_hotel(hotels, req)
        state["recommended"] = (f, h)
        if f and h:
            total = round(f["converted"] + h["total_converted"], 2)
            out.append(f"\n**Recommendation:** {f['flight_number']} {req['cabin']} and {h['name']} for {req['nights']} "
                       f"nights, about {money(total, cur)} in total, "
                       f"{'within the travel policy' if f['within_policy'] and h['within_cap'] else 'which needs manager approval'}. "
                       "Say \"Hold the recommended options\" to hold them for 24 hours, or name another "
                       "flight and hotel.")
        return "\n".join(out)

    def _flights(self, req, traveler):
        cur, d, out = traveler["preferred_currency"], req["depart"], []
        for f in self.data.flights.values():
            if f["origin"] != req["origin"] or f["destination"] != req["destination"]:
                continue
            if str(d.isoweekday()) not in str(f.get("days", "1234567")):
                continue
            c = f["cabins"].get(req["cabin"])
            if not c:
                continue
            out.append({"flight_id": f["flight_id"], "flight_number": f["flight_number"], "airline": f["airline"],
                        "depart": f["depart_time"], "arrive": f["arrive_time"],
                        "arrive_next_day": int(f.get("arrive_day_offset", 0)) > 0,
                        "duration_min": f["duration_min"], "stops": f.get("stops", 0), "fare": c["fare"],
                        "currency": f["currency"], "converted": convert(c["fare"], f["currency"], cur),
                        "refundable": bool(c.get("refundable")), "change_fee": c.get("change_fee", 0),
                        "baggage_kg": f.get("baggage_kg", {}).get(req["cabin"]),
                        "within_policy": _cabin_allowed(req["cabin"], traveler, f["duration_min"]),
                        "available": int(c.get("seats", 0)) >= 1})
        out.sort(key=lambda x: (not x["available"], x["converted"]))
        return out

    def _hotels(self, req, traveler):
        cur, cap, out = traveler["preferred_currency"], float(traveler["hotel_cap_per_night"]), []
        for h in self.data.hotels.values():
            if h["city_code"] != req["city"]:
                continue
            if req["area"] != "Any" and h.get("area") != req["area"]:
                continue
            fcd = int(h.get("free_cancel_days", 0))
            if req["free_cancellation"] and fcd < 1:
                continue
            if int(h.get("rooms_available", 0)) < 1:
                continue
            nightly = convert(h["nightly_rate"], h["currency"], cur)
            out.append({"hotel_id": h["hotel_id"], "name": h["name"], "area": h.get("area"), "stars": h.get("stars"),
                        "nightly_rate": h["nightly_rate"], "currency": h["currency"], "nightly_converted": nightly,
                        "total_converted": round(nightly * req["nights"], 2), "within_cap": nightly <= cap,
                        "free_until": req["depart"] - timedelta(days=fcd) if fcd else None})
        out.sort(key=lambda x: x["nightly_converted"])
        return out

    # Step 4: hold.

    def _hold(self, state, traveler, t):
        if "flights" not in state:
            return "Tell me about the trip first, so I can search flights and hotels."
        f = next((x for x in state["flights"] if x["flight_number"].lower() in t or x["flight_id"].lower() in t), None)
        h = next((x for x in state["hotels"] if x["name"].lower() in t or x["hotel_id"].lower() in t), None)
        rec_f, rec_h = state.get("recommended", (None, None))
        f, h = f or rec_f, h or rec_h
        if not f or not h:
            return "I need one available flight and one hotel to hold. Please name them."
        if not f["available"]:
            return f"{f['flight_number']} economy is sold out, so I can't hold it."

        req, cur = state["request"], traveler["preferred_currency"]
        flags = []
        if not f["within_policy"]:
            flags.append(f"{req['cabin']} on {f['flight_id']} is outside the travel policy and needs manager approval")
        if not h["within_cap"]:
            flags.append(f"{h['hotel_id']} at {h['nightly_converted']} {cur} a night is above the "
                         f"{float(traveler['hotel_cap_per_night'])} {cur} cap")
        now = datetime.now(timezone.utc)
        booking = {
            "booking_id": "BK-" + uuid.uuid4().hex[:8].upper(), "traveler_id": traveler["traveler_id"],
            "status": "HELD",
            "items": [
                {"type": "flight", "flight_id": f["flight_id"], "date": req["depart"].isoformat(), "cabin": req["cabin"],
                 "price": float(f["fare"]), "currency": f["currency"], "refundable": f["refundable"],
                 "change_fee": f["change_fee"]},
                {"type": "hotel", "hotel_id": h["hotel_id"], "check_in": req["depart"].isoformat(),
                 "check_out": (req["depart"] + timedelta(days=req["nights"])).isoformat(), "nights": req["nights"],
                 "price": round(float(h["nightly_rate"]) * req["nights"], 2), "currency": h["currency"],
                 "free_cancellation_until": h["free_until"].isoformat() if h["free_until"] else None},
            ],
            "total": round(f["converted"] + h["total_converted"], 2), "currency": cur, "policy_flags": flags,
            "created_at": now.isoformat(timespec="seconds"),
            "hold_expires_at": (now + timedelta(hours=24)).isoformat(timespec="seconds"),
        }
        self.data.bookings[booking["booking_id"]] = booking
        state["booking_id"] = booking["booking_id"]
        expires = (now + timedelta(hours=24)).strftime("%d %B %Y %H:%M UTC")
        out = [f"I've held booking **{booking['booking_id']}** until {expires}. Nothing has been charged.",
               "",
               f"- **Flight:** {f['flight_number']} {req['origin']} → {req['destination']}, {req['depart'].isoformat()}, "
               f"departs {f['depart']}, {req['cabin']}, {money(f['fare'], f['currency'])} (≈ {money(f['converted'], cur)})",
               f"- **Hotel:** {h['name']}, {h['area']}, {req['nights']} nights, "
               f"{money(float(h['nightly_rate']) * req['nights'], h['currency'])} (≈ {money(h['total_converted'], cur)})",
               f"- **Total:** {money(booking['total'], cur)} (indicative)",
               "",
               *_terms(booking),
               ]
        out.append("\nOut of policy: " + "; ".join(flags) + ". This needs manager approval before confirming."
                   if flags else "\nThis itinerary is within your travel policy.")
        out.append("\nTo book it, reply \"Yes, please confirm this booking\".")
        return "\n".join(out)

    # Step 5: cancellation policy.

    def _explain(self, state):
        booking = self.data.get_booking(state.get("booking_id", ""))
        if not booking:
            return "Hold a flight and hotel first, and I'll explain the cancellation terms for them."
        return "\n".join([f"Cancellation terms for booking **{booking['booking_id']}**:", "", *_terms(booking),
                          "- Cancelling after departure, or not boarding, forfeits the flight fare.",
                          "- Not showing up at the hotel refunds nothing.",
                          "", "Sources: fare-rules-and-baggage.md, hotel-cancellation-policies.md."])

    # Step 6: final confirmation.

    def _confirm(self, state):
        booking = self.data.get_booking(state.get("booking_id", ""))
        if not booking:
            return "There's no held booking to confirm yet."
        if booking["status"] != "HELD":
            return f"Booking {booking['booking_id']} is already {booking['status']}."
        if booking["policy_flags"]:
            return (f"Booking {booking['booking_id']} is outside the travel policy ("
                    + "; ".join(booking["policy_flags"]) + "). I can confirm it once your manager has approved it.")
        booking["status"] = "CONFIRMED"
        return "\n".join([f"Booking **{booking['booking_id']}** is confirmed: "
                          f"{money(booking['total'], booking['currency'])} (indicative).", "", *_terms(booking)])


def _terms(booking):
    lines = []
    for it in booking["items"]:
        if it["type"] == "flight":
            if it["refundable"]:
                lines.append("- **Flight:** Refundable. Full refund if you cancel before departure. "
                             "Changes are free, plus any fare difference.")
            else:
                lines.append(f"- **Flight:** Non-refundable. Changes cost {money(it['change_fee'], it['currency'])} "
                             "plus any fare difference.")
        else:
            until = it.get("free_cancellation_until")
            if until:
                lines.append(f"- **Hotel:** Free cancellation until {day_month(date.fromisoformat(until))}, "
                             "then non-refundable.")
            else:
                lines.append("- **Hotel:** Non-refundable.")
    return lines


def _cabin_allowed(cabin, traveler, duration_min):
    """Corporate travel policy: business only for business_over_6h, on flights over 360 minutes."""
    if cabin == "economy":
        return True
    return traveler.get("cabin_policy") == "business_over_6h" and int(duration_min) > 360


def _budget(amount, budget):
    if not budget:
        return "–"
    return "Within" if amount <= budget else "Over budget"


def _recommend_flight(flights, req):
    pool = [f for f in flights if f["available"]]
    pool = [f for f in pool if f["within_policy"]] or pool
    if req["refundable_flight"]:
        pool = [f for f in pool if f["refundable"]] or pool
    if req["flight_budget"]:
        pool = [f for f in pool if f["converted"] <= req["flight_budget"]] or pool
    pool = [f for f in pool if f["stops"] == 0] or pool
    return min(pool, key=lambda f: f["converted"], default=None)


def _recommend_hotel(hotels, req):
    pool = [h for h in hotels if h["within_cap"]] or hotels
    if req["hotel_budget"]:
        pool = [h for h in pool if h["nightly_converted"] <= req["hotel_budget"]] or pool
    return min(pool, key=lambda h: h["nightly_converted"], default=None)


def _amount(pattern, text):
    m = re.search(pattern, text, re.IGNORECASE)
    return float(m.group(1).replace(",", "")) if m else 0.0


def _parse_request(text, traveler):
    route = re.search(r"\bfrom\s+([a-z]{3})\s+to\s+([a-z]{3})\b", text, re.IGNORECASE)
    origin = route.group(1).upper() if route else traveler["home_airport"]
    destination = route.group(2).upper() if route else ""
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
    nights = re.search(r"(\d+)\s+nights?", text, re.IGNORECASE)
    city = re.search(r"hotel in\s+([A-Z]{3})\b", text)
    lowered = text.lower()
    area = next((a for a in HOTEL_AREAS[1:] if a.lower() in lowered), "Any")
    cabin = re.search(r"\b(economy|business) flight", text, re.IGNORECASE)
    return {"origin": origin, "destination": destination,
            "cabin": cabin.group(1).lower() if cabin else "economy",
            "depart": date.fromisoformat(dates[0]) if dates else None,
            "nights": int(nights.group(1)) if nights else 1,
            "city": city.group(1) if city else city_for_airport(destination),
            "area": area,
            "flight_budget": _amount(r"flight budget is\s+[a-z]{3}\s+([\d,.]+)", text),
            "hotel_budget": _amount(r"hotel budget is\s+[a-z]{3}\s+([\d,.]+)", text),
            "refundable_flight": "refundable flight" in lowered,
            "free_cancellation": "free hotel cancellation" in lowered or "free cancellation" in lowered}
