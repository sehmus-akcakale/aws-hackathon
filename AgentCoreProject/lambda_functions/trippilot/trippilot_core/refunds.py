"""Refunds per booking item and scenario, from fare-rules-and-baggage.md, hotel-cancellation-policies.md
and disruption-and-rebooking.md.

- HELD booking: nothing was charged, so nothing is refunded or lost.
- Flight, traveller cancels before departure: refundable fare gets the full fare back; non-refundable
  gets nothing. On or after the flight date counts as after departure, because the data has no
  time zones; cancelling after departure, or a no-show, forfeits the fare.
- Flight, airline cancels: full refund on any fare type.
- Hotel: full refund on or before free_cancellation_until; nothing after it, on a non-refundable rate
  (free_cancel_days 0) or for a no-show. An airline cancellation doesn't change the hotel's terms.

Amounts are in each item's original currency; totals are converted to the booking currency and
labelled indicative.
"""

from datetime import date

from . import pricing

SCENARIOS = {
    "traveler_cancels": "The traveller cancels the booking",
    "airline_cancels_flight": "The airline cancels the flight",
    "no_show": "The traveller doesn't travel or doesn't show up",
}


def _day(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def item_refund(item, booking_status, scenario, on_date):
    on_date = _day(on_date)
    paid = float(item.get("price", 0))
    out = {"type": item["type"], "id": item.get("flight_id") or item.get("hotel_id"), "currency": item["currency"]}
    if booking_status == "HELD":
        return {**out, "charged": 0.0, "refund": 0.0, "lost": 0.0,
                "rule": "Nothing was charged; the hold is released."}
    if item["type"] == "flight":
        departed = on_date >= _day(item["date"])
        if scenario == "airline_cancels_flight":
            refund, rule = paid, "Airline cancellation: full refund on any fare type."
        elif scenario == "no_show" or departed:
            refund, rule = 0.0, "Cancelling after departure, or not boarding, forfeits the fare."
        elif item.get("refundable"):
            refund, rule = paid, "Refundable fare: full refund before departure."
        else:
            refund, rule = 0.0, "Non-refundable fare: no refund."
    else:
        until = item.get("free_cancellation_until")
        if scenario == "no_show":
            refund, rule = 0.0, "No-show: nothing is refunded."
        elif not until:
            refund, rule = 0.0, "Non-refundable rate: nothing is refunded."
        elif on_date <= _day(until):
            refund, rule = paid, f"Free cancellation until {until}: full refund."
        else:
            refund, rule = 0.0, f"The free cancellation deadline ({until}) has passed: nothing is refunded."
    refund = round(refund, 2)
    return {**out, "charged": paid, "refund": refund, "lost": round(paid - refund, 2), "rule": rule}


def preview(booking, scenario="traveler_cancels", on_date=None):
    if scenario not in SCENARIOS:
        return {"error": f"unknown scenario {scenario!r}; use one of {', '.join(SCENARIOS)}"}
    on_date = _day(on_date or date.today())
    cur = booking["currency"]
    items = [item_refund(i, booking["status"], scenario, on_date) for i in booking.get("items", [])]
    refund_total = round(sum(pricing.convert(i["refund"], i["currency"], cur) for i in items), 2)
    lost_total = round(sum(pricing.convert(i["lost"], i["currency"], cur) for i in items), 2)
    return {"booking_id": booking["booking_id"], "status": booking["status"], "scenario": scenario,
            "scenario_description": SCENARIOS[scenario], "on_date": on_date.isoformat(), "items": items,
            "refund_total": refund_total, "lost_total": lost_total, "currency": cur, "indicative": True,
            "rates_note": pricing.RATES_NOTE}
