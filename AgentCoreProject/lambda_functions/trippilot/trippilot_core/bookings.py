"""Holds, confirmations, cancellations and rebookings.

hold() behaves like handler.hold_booking (same checks, prices, booking shape and messages), plus the
traveller's budgets. confirm(), cancel() and rebook() each use an approval (approvals.py) and change the
booking with a conditional update, so a repeated or concurrent request fails instead of applying twice.
Without transactions, an approval is marked used before the booking changes. If the booking update then
fails, the approval stays used and the booking unchanged, which fails safe.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from . import approvals, disruption, policy, pricing, refunds
from .store import MISSING, ConditionFailed

HOLD_TTL = timedelta(hours=24)


def _err(code, message):
    return {"error": message, "code": code}


def _day(value):
    return date.fromisoformat(str(value)[:10])


def hold(store, catalog, traveler_id, flight_id="", flight_date="", cabin="economy", hotel_id="", check_in="",
         check_out="", budgets=None, now=None):
    now = now or datetime.now(timezone.utc)
    traveler = catalog.traveler(traveler_id)
    if not traveler:
        return _err("TRAVELER_NOT_FOUND", f"traveler {traveler_id} not found")
    if not flight_id and not hotel_id:
        return _err("NOTHING_TO_HOLD", "give a flight_id, a hotel_id, or both")
    pay_cur = traveler.get("preferred_currency", "USD")
    items, flight, hotel = [], None, None
    flight_cost = nightly = hotel_total = None
    cabin = str(cabin).lower()
    if flight_id:
        flight = catalog.flight(flight_id)
        if not flight:
            return _err("FLIGHT_NOT_FOUND", f"flight {flight_id} not found")
        d = _day(flight_date)
        if str(d.isoweekday()) not in str(flight.get("days", "1234567")):
            return _err("NOT_OPERATING", f"{flight_id} does not operate on {d.isoformat()}")
        c = flight.get("cabins", {}).get(cabin)
        if not c or int(c.get("seats", 0)) < 1:
            return _err("SOLD_OUT", f"no {cabin} seats on {flight_id}")
        flight_cost = pricing.convert(c["fare"], flight["currency"], pay_cur)
        items.append({"type": "flight", "flight_id": flight_id, "date": d.isoformat(), "cabin": cabin,
                      "price": float(c["fare"]), "currency": flight["currency"],
                      "refundable": bool(c.get("refundable", False)), "change_fee": c.get("change_fee", 0)})
    if hotel_id:
        hotel = catalog.hotel(hotel_id)
        if not hotel:
            return _err("HOTEL_NOT_FOUND", f"hotel {hotel_id} not found")
        ci, co = _day(check_in), _day(check_out)
        nights = (co - ci).days
        if nights <= 0:
            return _err("BAD_DATES", "check_out must be after check_in")
        if int(hotel.get("rooms_available", 0)) < 1:
            return _err("FULLY_BOOKED", f"no rooms available at {hotel_id}")
        nightly, hotel_total = pricing.hotel_cost(hotel["nightly_rate"], hotel["currency"], nights, pay_cur)
        fcd = int(hotel.get("free_cancel_days", 0))
        items.append({"type": "hotel", "hotel_id": hotel_id, "check_in": ci.isoformat(), "check_out": co.isoformat(),
                      "nights": nights, "price": pricing.stay_total(hotel["nightly_rate"], nights),
                      "currency": hotel["currency"],
                      "free_cancellation_until": (ci - timedelta(days=fcd)).isoformat() if fcd else None})

    result = policy.evaluate(traveler, pay_cur, flight=flight, cabin=cabin, flight_cost=flight_cost, hotel=hotel,
                             nightly=nightly, hotel_total=hotel_total, budgets=budgets)
    total = round((flight_cost or 0.0) + (hotel_total or 0.0), 2)
    booking = {"booking_id": "BK-" + uuid.uuid4().hex[:8].upper(), "record_type": "booking",
               "traveler_id": str(traveler_id), "status": "HELD", "items": items, "total": total, "currency": pay_cur,
               "policy_flags": [f["message"] for f in result["flags"] if f["kind"] == "policy"],
               "budget_flags": [f["message"] for f in result["flags"] if f["kind"] == "budget"],
               "budget_usage": result["budget_usage"], "budgets": budgets or {}, "version": 1,
               "created_at": now.isoformat(timespec="seconds"),
               "hold_expires_at": (now + HOLD_TTL).isoformat(timespec="seconds"),
               "indicative": True, "rates_note": pricing.RATES_NOTE}
    store.put(booking)
    return booking


def _load(store, booking_id):
    b = store.get(str(booking_id))
    if not b or b.get("record_type", "booking") != "booking" or str(booking_id).startswith(("APPROVAL#", "DISRUPTION#")):
        return None
    return b


def _version_expect(b):
    return {"version": b["version"]} if "version" in b else {"version": MISSING}


def confirm(store, booking_id, now):
    b = _load(store, booking_id)
    if not b:
        return _err("NOT_FOUND", f"booking {booking_id} not found")
    if b["status"] != "HELD":
        return _err("NOT_HELD", f"booking {booking_id} is {b['status']}, not HELD")
    if datetime.fromisoformat(b["hold_expires_at"]) < now:
        try:
            store.update(b["booking_id"], {"status": "EXPIRED"}, expect={"status": "HELD"})
        except ConditionFailed:
            pass
        return _err("HOLD_EXPIRED", f"the hold on {booking_id} expired; search and hold again")
    try:
        approvals.consume(store, b["booking_id"], "confirm", approvals.confirm_quote(b), now,
                          require_manager=bool(b.get("policy_flags")))
    except approvals.ApprovalError as e:
        return e.as_result()
    try:
        store.update(b["booking_id"], {"status": "CONFIRMED", "confirmed_at": now.isoformat(timespec="seconds"),
                                       "version": b.get("version", 0) + 1},
                     expect={"status": "HELD", **_version_expect(b)})
    except ConditionFailed:
        return _err("NOT_HELD", f"booking {booking_id} changed while confirming; it is no longer HELD")
    return {"booking_id": b["booking_id"], "status": "CONFIRMED", "total": b["total"], "currency": b["currency"],
            "policy_flags": b.get("policy_flags", [])}


def cancel(store, booking_id, now, scenario="traveler_cancels"):
    b = _load(store, booking_id)
    if not b:
        return _err("NOT_FOUND", f"booking {booking_id} not found")
    if b["status"] in ("CANCELLED", "EXPIRED"):
        return _err("ALREADY_CLOSED", f"booking {booking_id} is already {b['status']}")
    preview = refunds.preview(b, scenario, now.date())
    if "error" in preview:
        return preview
    try:
        approvals.consume(store, b["booking_id"], "cancel", approvals.cancel_quote(b, preview), now)
    except approvals.ApprovalError as e:
        return e.as_result()
    try:
        store.update(b["booking_id"], {"status": "CANCELLED", "cancelled_at": now.isoformat(timespec="seconds"),
                                       "refund": preview, "version": b.get("version", 0) + 1},
                     expect={"status": b["status"], **_version_expect(b)})
    except ConditionFailed:
        return _err("CHANGED", f"booking {booking_id} changed while cancelling; check it and try again")
    return {"booking_id": b["booking_id"], "status": "CANCELLED", "refunds": preview["items"],
            "refund_total": preview["refund_total"], "currency": preview["currency"], "indicative": True}


def recovery(store, catalog_flights, booking_id):
    """The current disruption event for a booking and its recovery plan."""
    b = _load(store, booking_id)
    if not b:
        return _err("NOT_FOUND", f"booking {booking_id} not found")
    event = store.get(disruption.event_key(b["booking_id"]))
    if not event or event.get("resolved"):
        return {"booking_id": b["booking_id"], "event": None, "message": "No active disruption for this booking."}
    return disruption.recovery_plan(event, b, catalog_flights)


def rebook(store, catalog_flights, booking_id, flight_id, flight_date, now):
    b = _load(store, booking_id)
    if not b:
        return _err("NOT_FOUND", f"booking {booking_id} not found")
    if b["status"] not in ("CONFIRMED", "HELD"):
        return _err("NOT_ACTIVE", f"booking {booking_id} is {b['status']}")
    plan = recovery(store, catalog_flights, booking_id)
    if "error" in plan or not plan.get("event"):
        return plan if "error" in plan else _err("NO_DISRUPTION", plan["message"])
    option = next((o for o in plan["options"] if o["flight_id"] == flight_id and o["date"] == str(flight_date)[:10]), None)
    if not option:
        return _err("NOT_AN_OPTION", f"{flight_id} on {flight_date} is not one of the recovery options")
    event = plan["event"]
    try:
        approvals.consume(store, b["booking_id"], "rebook", approvals.rebook_quote(b, event, option), now)
    except approvals.ApprovalError as e:
        return e.as_result()

    old_flight = next(i for i in b["items"] if i["type"] == "flight")
    new_flight = {**old_flight, "flight_id": option["flight_id"], "date": option["date"],
                  "refundable": option["fare_terms"]["refundable"], "change_fee": option["fare_terms"]["change_fee"],
                  "rebooked_from": {"flight_id": old_flight["flight_id"], "date": old_flight["date"]}}
    items = [new_flight if i["type"] == "flight" else i for i in b["items"]]
    history = list(b.get("history", [])) + [{
        "at": now.isoformat(timespec="seconds"), "event_id": event["event_id"], "synthetic": True,
        "change": "flight rebooked after a simulated airline cancellation",
        "from": {"flight_id": old_flight["flight_id"], "date": old_flight["date"]},
        "to": {"flight_id": option["flight_id"], "date": option["date"]},
        "hotel": option["hotel"], "net_additional_expense": option["costs"]["net_additional_expense"],
        "currency": option["costs"]["currency"]}]
    try:
        store.update(b["booking_id"], {"items": items, "history": history, "version": b.get("version", 0) + 1,
                                       "rebooked_at": now.isoformat(timespec="seconds")},
                     expect={"status": b["status"], **_version_expect(b)})
    except ConditionFailed:
        return _err("CHANGED", f"booking {booking_id} changed while rebooking; check it and try again")
    store.update(event["booking_id"], {"resolved": True, "resolved_at": now.isoformat(timespec="seconds")})
    updated = store.get(b["booking_id"])
    return {"booking_id": b["booking_id"], "status": updated["status"], "items": updated["items"],
            "total": updated["total"], "currency": updated["currency"],
            "net_additional_expense": option["costs"]["net_additional_expense"], "hotel": option["hotel"],
            "fare_terms": option["fare_terms"], "synthetic_event": True, "label": disruption.SYNTHETIC_LABEL}
