"""Pricing of a flight leg and a hotel stay, with refundability and cancellation exposure.

Rules come from fare-rules-and-baggage.md and hotel-cancellation-policies.md:
- A refundable fare is refunded in full before departure; a non-refundable fare is not refunded.
- A hotel with free_cancel_days > 0 is refunded in full on or before (check-in - free_cancel_days);
  with 0 it is non-refundable.
"""
from datetime import date, timedelta

from .money import convert, num, r2

CABINS = ("economy", "business")


def day(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def operates_on(flight: dict, travel_date) -> bool:
    return str(day(travel_date).isoweekday()) in str(flight.get("days", "1234567"))


def arrival_date(flight: dict, travel_date) -> date:
    """Arrival date from the flight's own arrive_day_offset. The data has no time zones, so only the
    calendar date is derived; arrival clock times are shown as listed, in local time."""
    return day(travel_date) + timedelta(days=int(flight.get("arrive_day_offset", 0)))


def price_flight(flight: dict, travel_date, cabin: str, passengers: int, pay_currency: str) -> dict:
    cabin = str(cabin).lower()
    c = (flight.get("cabins") or {}).get(cabin)
    if not c:
        raise ValueError(f"{flight['flight_id']} has no {cabin} cabin")
    pax = int(passengers)
    fare_total = r2(c["fare"]) * pax
    ccy = flight["currency"]
    refundable = bool(c.get("refundable", False))
    total_pay = convert(fare_total, ccy, pay_currency)
    return {
        "type": "flight",
        "flight_id": flight["flight_id"],
        "airline": flight.get("airline"),
        "flight_number": flight.get("flight_number"),
        "origin": flight.get("origin"),
        "destination": flight.get("destination"),
        "date": day(travel_date).isoformat(),
        "depart": flight.get("depart_time"),
        "arrive": flight.get("arrive_time"),
        "arrival_date": arrival_date(flight, travel_date).isoformat(),
        "duration_min": int(flight.get("duration_min", 0)),
        "stops": int(flight.get("stops", 0)),
        "cabin": cabin,
        "passengers": pax,
        "price": num(fare_total),
        "currency": ccy,
        "price_pay": num(total_pay),
        "pay_currency": pay_currency,
        "refundable": refundable,
        "change_fee": num(r2(c.get("change_fee", 0)) * pax),
        "baggage_kg": (flight.get("baggage_kg") or {}).get(cabin),
        "seats_left": int(c.get("seats", 0)),
        "available": int(c.get("seats", 0)) >= pax,
        # Money lost if the traveler cancels before departure.
        "cancellation_exposure_pay": 0.0 if refundable else num(total_pay),
        "refundable_amount_pay": num(total_pay) if refundable else 0.0,
    }


def price_hotel(hotel: dict, check_in, check_out, pay_currency: str) -> dict:
    ci, co = day(check_in), day(check_out)
    nights = (co - ci).days
    if nights <= 0:
        raise ValueError("check_out must be after check_in")
    ccy = hotel["currency"]
    nightly_pay = convert(hotel["nightly_rate"], ccy, pay_currency)
    total_pay = r2(nightly_pay * nights)
    fcd = int(hotel.get("free_cancel_days", 0))
    refundable = fcd > 0
    return {
        "type": "hotel",
        "hotel_id": hotel["hotel_id"],
        "name": hotel.get("name"),
        "city": hotel.get("city"),
        "area": hotel.get("area"),
        "stars": hotel.get("stars"),
        "check_in": ci.isoformat(),
        "check_out": co.isoformat(),
        "nights": nights,
        "nightly_rate": num(hotel["nightly_rate"]),
        "price": num(r2(hotel["nightly_rate"]) * nights),
        "currency": ccy,
        "nightly_pay": num(nightly_pay),
        "price_pay": num(total_pay),
        "pay_currency": pay_currency,
        "free_cancel_days": fcd,
        "free_cancellation_until": (ci - timedelta(days=fcd)).isoformat() if refundable else None,
        "breakfast_included": bool(hotel.get("breakfast_included", False)),
        "rooms_left": int(hotel.get("rooms_available", 0)),
        "available": int(hotel.get("rooms_available", 0)) >= 1,
        # Before the free-cancellation deadline only a non-refundable rate is at risk.
        "cancellation_exposure_pay": 0.0 if refundable else num(total_pay),
        "refundable_amount_pay": num(total_pay) if refundable else 0.0,
    }
