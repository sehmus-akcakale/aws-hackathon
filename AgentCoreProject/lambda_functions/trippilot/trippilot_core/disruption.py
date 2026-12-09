"""Simulated flight disruptions and replacement itineraries.

Events are synthetic: the application creates them for a demo, never an airline feed. Rules follow
disruption-and-rebooking.md: when the airline cancels, the traveler gets a free rebooking on the same
route and cabin (no change fee, no fare difference) or a full refund; the hotel keeps its own terms.
"""
import uuid
from datetime import datetime, timedelta, timezone

from .money import D, convert, num, r2
from .pricing import arrival_date, day, operates_on, price_flight

EVENT_TYPES = ("CANCELLED",)


def flight_item(booking: dict) -> dict | None:
    return next((i for i in booking.get("items", []) if i["type"] == "flight"), None)


def hotel_item(booking: dict) -> dict | None:
    return next((i for i in booking.get("items", []) if i["type"] == "hotel"), None)


def simulate_cancellation(booking: dict, notice_hours: int = 30, now: datetime | None = None) -> dict:
    """A synthetic airline cancellation of the booked flight, notified `notice_hours` before departure."""
    f = flight_item(booking)
    if not f:
        raise ValueError(f"booking {booking['booking_id']} has no flight to disrupt")
    if booking.get("status") != "CONFIRMED":
        raise ValueError(f"booking {booking['booking_id']} is {booking.get('status')}; only a confirmed "
                         f"booking can be disrupted")
    depart = datetime.fromisoformat(f"{f['date']}T{f.get('depart', '00:00')}")
    return {
        "event_id": "EVT-" + uuid.uuid4().hex[:8].upper(),
        "type": "CANCELLED",
        "synthetic": True,
        "label": "SIMULATED EVENT - not a real airline notification",
        "booking_id": booking["booking_id"],
        "flight_id": f["flight_id"],
        "flight_number": f.get("flight_number"),
        "flight_date": f["date"],
        "notified_at": (depart - timedelta(hours=notice_hours)).isoformat(timespec="minutes"),
        "reason": "Operational cancellation by the airline (simulated)",
        "caused_by": "airline",
        "status": "OPEN",
        "created_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
    }


def _departs(flight: dict, travel_date) -> datetime:
    return datetime.fromisoformat(f"{day(travel_date).isoformat()}T{flight['depart_time']}")


def replacement_options(booking: dict, event: dict, flights: list, traveler: dict,
                        days_ahead: int = 1, limit: int = 4) -> dict:
    orig = flight_item(booking)
    hotel = hotel_item(booking)
    pay = booking.get("currency", traveler.get("preferred_currency", "USD"))
    route = next((f for f in flights if f["flight_id"] == orig["flight_id"]), None)
    if route is None:
        raise ValueError(f"flight {orig['flight_id']} not found")
    pax = int(orig.get("passengers", 1))
    cabin = orig["cabin"]
    notified = datetime.fromisoformat(event["notified_at"])
    base = day(event["flight_date"])
    orig_paid_pay = convert(orig["price"], orig["currency"], pay)
    candidates, skipped = [], []
    for offset in range(days_ahead + 1):
        d = base + timedelta(days=offset)
        for f in flights:
            if f["origin"] != route["origin"] or f["destination"] != route["destination"]:
                continue
            if f["flight_id"] == event["flight_id"] and d == base:
                continue
            if not operates_on(f, d) or cabin not in (f.get("cabins") or {}):
                continue
            if _departs(f, d) <= notified:
                skipped.append(f"{f['flight_id']} on {d.isoformat()} departs before the notification")
                continue
            p = price_flight(f, d, cabin, pax, pay)
            if not p["available"]:
                skipped.append(f"{f['flight_id']} on {d.isoformat()}: {cabin} sold out")
                continue
            arr = arrival_date(f, d)
            nights_lost, unused_value, hotel_action = 0, D(0), "none"
            if hotel:
                ci = day(hotel["check_in"])
                nights_lost = max(0, (arr - ci).days)
                hotel_action = "keep" if nights_lost == 0 else "keep_late_arrival"
                nightly_pay = convert(hotel["nightly_rate"], hotel["currency"], pay)
                unused_value = r2(nightly_pay * nights_lost)
            fare_diff = r2(convert(p["price"], p["currency"], pay) - orig_paid_pay)
            new_exposure = D(0) if p["refundable"] else orig_paid_pay
            old_exposure = D(0) if orig.get("refundable") else orig_paid_pay
            candidates.append({
                "flight_id": f["flight_id"], "flight_number": f.get("flight_number"),
                "airline": f.get("airline"), "date": d.isoformat(), "depart": f["depart_time"],
                "arrive": f["arrive_time"], "arrival_date": arr.isoformat(), "stops": p["stops"],
                "duration_min": p["duration_min"], "cabin": cabin, "seats_left": p["seats_left"],
                "listed_fare": p["price"], "listed_currency": p["currency"],
                "refundable": p["refundable"], "change_fee": p["change_fee"],
                "hotel_action": hotel_action,
                "hotel_preserved": hotel_action in ("keep", "none"),
                "hotel_nights_lost": nights_lost,
                "financials": {
                    "currency": pay,
                    "original_flight_paid": num(orig_paid_pay),
                    "fare_difference": num(fare_diff),
                    "fare_difference_charged": 0.0,
                    "change_fee_charged": 0.0,
                    "hotel_additional_charge": 0.0,
                    "net_additional_expense": 0.0,
                    "unused_hotel_value": num(unused_value),
                    "cancellation_exposure_before": num(old_exposure),
                    "cancellation_exposure_after": num(new_exposure),
                    "basis": "airline cancellation: free rebooking on the same route and cabin, no change "
                             "fee and no fare difference; the hotel booking is kept under its own terms",
                },
            })
    candidates.sort(key=lambda c: (not c["hotel_preserved"], c["hotel_nights_lost"],
                                   c["financials"]["net_additional_expense"],
                                   c["refundable"] != bool(orig.get("refundable")),
                                   c["arrival_date"], c["arrive"]))
    return {
        "booking_id": booking["booking_id"],
        "event": event,
        "original": {"flight": orig, "hotel": hotel, "total": booking.get("total"), "currency": pay},
        "options": candidates[:limit],
        "refund_alternative": {"flight_refund": num(orig_paid_pay), "currency": pay,
                               "rule": "airline cancelled: full refund on any fare type"},
        "not_offered": skipped,
        "recommended": candidates[0]["flight_id"] + "|" + candidates[0]["date"] if candidates else None,
        "fx": "Converted amounts are indicative.",
    }


def find_option(options: dict, flight_id: str, flight_date: str) -> dict | None:
    return next((o for o in options["options"] if o["flight_id"] == flight_id
                 and o["date"] == day(flight_date).isoformat()), None)
