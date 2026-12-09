"""Simulated flight disruptions and replacement itineraries.

Events are synthetic: the UI's "Simulate flight cancellation" action creates one, and every event and
plan is labelled as simulated. Rules from disruption-and-rebooking.md:

- When the airline cancels, the traveller may choose a free rebooking on the same route (no change fee
  and no fare difference in the same cabin) or a full refund, on any fare type.
- Search the same route on the same day and the next day, in the same cabin, closest options first.
- If the new arrival date is later than the hotel check-in, the hotel is affected.

TripPilot is a booking tool, not the airline: the replacement flight's fare terms are shown as the
inventory lists them, and the airline sets the final terms. Assumptions, also returned with each plan:
- The amount paid for the flight stays the same, because the fare difference is waived.
- If the traveller arrives late, the hotel is told and keeps the remaining nights. Missed nights cost
  nothing up to the free cancellation deadline and are lost after it.
- Times are local with no time zones, so "already departed" compares local times at the origin.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from . import pricing, refunds

NOTICE = {
    # name: (days before the flight date, local time the airline tells us)
    "same_day": (0, "12:00"),
    "two_days_before": (2, "10:00"),
}
SYNTHETIC_LABEL = "Simulated disruption for the workshop demo. No real flight was cancelled."
FARE_TERMS_NOTE = ("TripPilot shows the replacement flight's terms as listed in the inventory. "
                   "The airline sets the final terms of the rebooked ticket.")
ASSUMPTIONS = [
    "The fare difference and change fee are waived for an airline cancellation in the same cabin.",
    "If the traveller arrives late, the hotel keeps the remaining nights; missed nights are lost after the free cancellation deadline.",
    "Departure times are local at the origin; the data has no time zones.",
]


def event_key(booking_id):
    return f"DISRUPTION#{booking_id}"


def _day(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def _at(day, hhmm):
    return datetime.fromisoformat(f"{_day(day).isoformat()}T{hhmm}")


def _items(booking):
    flight = next((i for i in booking.get("items", []) if i["type"] == "flight"), None)
    hotel = next((i for i in booking.get("items", []) if i["type"] == "hotel"), None)
    return flight, hotel


def make_event(booking, notice="same_day", now=None):
    """A synthetic AIRLINE_CANCELLED event for the booking's flight. Only app actions call this."""
    if notice not in NOTICE:
        return {"error": f"notice must be one of {', '.join(NOTICE)}"}
    flight, _ = _items(booking)
    if not flight:
        return {"error": f"booking {booking['booking_id']} has no flight"}
    days_before, hhmm = NOTICE[notice]
    notified = _at(_day(flight["date"]) - timedelta(days=days_before), hhmm)
    return {"booking_id": event_key(booking["booking_id"]), "record_type": "disruption_event",
            "event_id": "EVT-" + uuid.uuid4().hex[:8].upper(), "target_booking_id": booking["booking_id"],
            "type": "AIRLINE_CANCELLED", "flight_id": flight["flight_id"], "flight_date": flight["date"],
            "cabin": flight.get("cabin", "economy"), "notice": notice,
            "notified_at_local": notified.isoformat(timespec="minutes"), "synthetic": True,
            "label": SYNTHETIC_LABEL,
            "created_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")}


def _hotel_impact(hotel, arrival_date, notified_date, currency):
    if not hotel:
        return {"keeps_hotel": False, "nights_missed": 0, "lost": 0.0, "lost_converted": 0.0, "note": "No hotel."}
    check_in, nights = _day(hotel["check_in"]), int(hotel.get("nights", 1))
    if arrival_date <= check_in:
        return {"keeps_hotel": True, "nights_missed": 0, "lost": 0.0, "lost_converted": 0.0,
                "currency": hotel["currency"], "note": "Arrives in time for check-in; the hotel is unchanged."}
    missed = min((arrival_date - check_in).days, nights)
    nightly = float(hotel["price"]) / nights
    until = hotel.get("free_cancellation_until")
    if until and notified_date <= _day(until):
        lost, note = 0.0, f"Arrives {missed} night(s) late; the stay can be changed free of charge until {until}."
    else:
        lost = round(nightly * missed, 2)
        note = (f"Arrives {missed} night(s) late. The free cancellation deadline has passed, so "
                f"{missed} night(s) are lost." if until else
                f"Arrives {missed} night(s) late. The rate is non-refundable, so {missed} night(s) are lost.")
    return {"keeps_hotel": missed < nights, "nights_missed": missed, "lost": lost,
            "lost_converted": pricing.convert(lost, hotel["currency"], currency), "currency": hotel["currency"],
            "note": note}


def recovery_plan(event, booking, flights, max_options=3):
    """Replacement flights plus the full-refund alternative, with the money compared."""
    flight_item, hotel_item = _items(booking)
    cur = booking["currency"]
    notified = datetime.fromisoformat(event["notified_at_local"])
    original = next((f for f in flights if f["flight_id"] == event["flight_id"]), None)
    if not original or not flight_item:
        return {"error": "the cancelled flight isn't in the inventory or the booking"}
    cabin = event.get("cabin", "economy")

    candidates = []
    for offset in (0, 1):
        day = _day(event["flight_date"]) + timedelta(days=offset)
        for f in flights:
            if f["origin"] != original["origin"] or f["destination"] != original["destination"]:
                continue
            if offset == 0 and f["flight_id"] == event["flight_id"]:
                continue  # the cancelled departure
            if str(day.isoweekday()) not in str(f.get("days", "1234567")):
                continue
            c = f.get("cabins", {}).get(cabin)
            if not c or int(c.get("seats", 0)) < 1:
                continue
            departs = _at(day, f["depart_time"])
            if departs <= notified:
                continue  # already departed when the airline told us
            arrival_date = day + timedelta(days=int(f.get("arrive_day_offset", 0)))
            candidates.append((arrival_date, f["arrive_time"], f, day))
    candidates.sort(key=lambda x: (x[0], x[1]))

    options = []
    for arrival_date, _, f, day in candidates[:max_options]:
        c = f["cabins"][cabin]
        impact = _hotel_impact(hotel_item, arrival_date, notified.date(), cur)
        fare_difference = round(float(c["fare"]) - float(flight_item["price"]), 2)
        options.append({
            "kind": "rebook", "flight_id": f["flight_id"], "flight_number": f["flight_number"],
            "airline": f["airline"], "date": day.isoformat(), "depart": f["depart_time"], "arrive": f["arrive_time"],
            "arrival_date": arrival_date.isoformat(), "stops": f.get("stops", 0), "cabin": cabin,
            "fare_terms": {"refundable": bool(c.get("refundable", False)), "change_fee": c.get("change_fee", 0),
                           "currency": f["currency"], "note": FARE_TERMS_NOTE},
            "hotel": impact,
            "costs": {"fare_difference": fare_difference, "fare_difference_currency": f["currency"],
                      "fare_difference_charged": 0.0, "change_fee_charged": 0.0,
                      "hotel_lost": impact["lost_converted"],
                      "net_additional_expense": impact["lost_converted"], "currency": cur}})

    refund = refunds.item_refund(flight_item, booking["status"], "airline_cancels_flight", notified.date())
    hotel_refund = (refunds.item_refund(hotel_item, booking["status"], "traveler_cancels", notified.date())
                    if hotel_item else None)
    hotel_lost = pricing.convert(hotel_refund["lost"], hotel_refund["currency"], cur) if hotel_refund else 0.0
    refund_option = {
        "kind": "refund", "flight_refund": refund["refund"], "flight_refund_currency": refund["currency"],
        "flight_refund_converted": pricing.convert(refund["refund"], refund["currency"], cur),
        "flight_rule": refund["rule"], "hotel_refund": hotel_refund,
        "costs": {"hotel_lost": hotel_lost, "net_additional_expense": hotel_lost, "currency": cur},
        "note": "Cancel the trip: the flight is refunded in full; the hotel follows its own cancellation terms."}

    recommended = (min(range(len(options)), key=lambda i: (options[i]["costs"]["net_additional_expense"],
                                                            options[i]["arrival_date"], options[i]["arrive"]))
                   if options else None)
    original_summary = {"flight_id": flight_item["flight_id"], "flight_number": original["flight_number"],
                        "date": flight_item["date"], "depart": original["depart_time"], "arrive": original["arrive_time"],
                        "price": float(flight_item["price"]), "currency": flight_item["currency"],
                        "refundable": bool(flight_item.get("refundable"))}
    return {"event": event, "booking_id": booking["booking_id"], "original_flight": original_summary,
            "hotel": hotel_item, "rule": "Airline cancellation: free rebooking on the same route, or a full refund, on any fare type.",
            "options": options, "refund_option": refund_option, "recommended_index": recommended,
            "currency": cur, "indicative": True, "rates_note": pricing.RATES_NOTE, "synthetic": True,
            "label": SYNTHETIC_LABEL, "assumptions": ASSUMPTIONS,
            "message": None if options else "No replacement flight with seats on the same route today or tomorrow."}
