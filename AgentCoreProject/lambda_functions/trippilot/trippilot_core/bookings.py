"""Booking operations: hold, approval subjects, confirm, cancel and rebook.

Confirm, cancel and rebook change money, so each one needs an approval created by the application
(approvals.py). The agent can only pass an approval id along; it cannot create one.
"""
import uuid
from datetime import datetime, timedelta, timezone

from . import approvals, disruption, policy, refunds
from .money import D, num, r2
from .pricing import day, operates_on, price_flight, price_hotel
from .repo import ConflictError

HOLD_HOURS = 24


class BookingError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message

    def as_dict(self):
        return {"error": self.message, "code": self.code}


def _now(now):
    return now or datetime.now(timezone.utc)


def _get(repo, booking_id) -> dict:
    b = repo.booking(str(booking_id))
    if not b:
        raise BookingError("BOOKING_NOT_FOUND", f"booking {booking_id} not found")
    return b


def hold(repo, traveler_id, flight_id="", flight_date="", cabin="economy", hotel_id="", check_in="",
         check_out="", passengers=1, budget=0, budget_currency="", now=None) -> dict:
    traveler = repo.traveler(str(traveler_id))
    if not traveler:
        raise BookingError("TRAVELER_NOT_FOUND", f"traveler {traveler_id} not found")
    if not flight_id and not hotel_id:
        raise BookingError("NOTHING_TO_HOLD", "give a flight_id, a hotel_id, or both")
    pay = traveler.get("preferred_currency", "USD")
    items, flags = [], []
    if flight_id:
        f = repo.flight(flight_id)
        if not f:
            raise BookingError("FLIGHT_NOT_FOUND", f"flight {flight_id} not found")
        if not operates_on(f, flight_date):
            raise BookingError("FLIGHT_NOT_OPERATING", f"{flight_id} does not operate on {day(flight_date)}")
        if str(cabin).lower() not in (f.get("cabins") or {}):
            raise BookingError("NO_SUCH_CABIN", f"{flight_id} has no {cabin} cabin")
        p = price_flight(f, flight_date, cabin, passengers, pay)
        if not p["available"]:
            raise BookingError("INSUFFICIENT_INVENTORY", f"only {p['seats_left']} {p['cabin']} seats left on "
                                                         f"{flight_id} for {p['passengers']} passenger(s)")
        flags += [v["message"] for v in policy.flight_violations(traveler, p)]
        items.append(p)
    if hotel_id:
        h = repo.hotel(hotel_id)
        if not h:
            raise BookingError("HOTEL_NOT_FOUND", f"hotel {hotel_id} not found")
        try:
            p = price_hotel(h, check_in, check_out, pay)
        except ValueError as e:
            raise BookingError("BAD_DATES", str(e)) from e
        if not p["available"]:
            raise BookingError("INSUFFICIENT_INVENTORY", f"no rooms available at {hotel_id}")
        flags += [v["message"] for v in policy.hotel_violations(traveler, p)]
        items.append(p)
    total = r2(sum(D(i["price_pay"]) for i in items))
    budget_info = policy.budget_status(total, pay, budget, budget_currency)
    flags += [v["message"] for v in policy.budget_violations(budget_info)]
    now = _now(now)
    booking = {
        "booking_id": "BK-" + uuid.uuid4().hex[:8].upper(), "traveler_id": str(traveler_id),
        "status": "HELD", "items": items, "total": num(total), "currency": pay,
        "refundable_amount": num(sum(D(i["refundable_amount_pay"]) for i in items)),
        "cancellation_exposure": num(sum(D(i["cancellation_exposure_pay"]) for i in items)),
        "policy_flags": flags, "budget": budget_info, "requires_manager_approval": bool(flags),
        "created_at": now.isoformat(timespec="seconds"),
        "hold_expires_at": (now + timedelta(hours=HOLD_HOURS)).isoformat(timespec="seconds"),
        "version": 1, "history": [{"at": now.isoformat(timespec="seconds"), "action": "HELD"}],
        "fx": "Converted amounts are indicative.",
    }
    repo.put_booking(booking)
    return booking


def _items_key(booking):
    return [{k: i.get(k) for k in ("type", "flight_id", "date", "cabin", "hotel_id", "check_in", "check_out",
                                   "price", "currency")} for i in booking.get("items", [])]


def approval_subject(repo, booking: dict, operation: str, params: dict | None = None, now=None):
    """(amount, currency, details) that an approval for `operation` must match. Used both when the
    application creates the approval and when the tool verifies it, so they cannot drift apart."""
    params = params or {}
    cur = booking.get("currency", "USD")
    if operation == "confirm":
        return booking["total"], cur, {"items": _items_key(booking)}
    if operation == "cancel":
        prev = refunds.preview(booking, _now(now).date(), "traveler")
        return prev["refund_total"], cur, {"items": _items_key(booking), "status": booking["status"]}
    if operation == "rebook":
        event = booking.get("disruption")
        if not event or event.get("status") != "OPEN":
            raise BookingError("NO_OPEN_DISRUPTION", f"booking {booking['booking_id']} has no open disruption")
        traveler = repo.traveler(booking["traveler_id"])
        opts = disruption.replacement_options(booking, event, repo.all_flights(), traveler)
        opt = disruption.find_option(opts, params.get("new_flight_id", ""), params.get("new_flight_date", ""))
        if not opt:
            raise BookingError("NOT_A_REPLACEMENT_OPTION", "that flight is not one of the replacement options")
        return (opt["financials"]["net_additional_expense"], cur,
                {"event_id": event["event_id"], "new_flight_id": opt["flight_id"], "new_flight_date": opt["date"],
                 "hotel_action": opt["hotel_action"]})
    raise BookingError("BAD_OPERATION", f"unknown operation {operation}")


def _authorize(repo, booking, operation, approval_id, key, params=None, now=None):
    amount, _, details = approval_subject(repo, booking, operation, params, now)
    rec = repo.approval(str(approval_id)) if approval_id else None
    approvals.verify(rec, operation=operation, booking_id=booking["booking_id"], amount=amount,
                     details=details, key=key, now=_now(now))
    return rec


def _consume(repo, approval_id, now):
    try:
        repo.consume_approval(approval_id, _now(now).isoformat(timespec="seconds"))
    except ConflictError as e:
        raise approvals.ApprovalError("APPROVAL_ALREADY_USED", "the approval has already been used") from e


def _update(repo, booking, fields):
    try:
        repo.update_booking(booking["booking_id"], booking.get("version", 1), fields)
    except ConflictError as e:
        raise BookingError("CONCURRENT_UPDATE", "the booking changed at the same time; look it up again") from e


def confirm(repo, booking_id, approval_id, key, now=None) -> dict:
    now = _now(now)
    b = _get(repo, booking_id)
    if b["status"] == "CONFIRMED":
        raise BookingError("ALREADY_CONFIRMED", f"booking {booking_id} is already confirmed")
    if b["status"] != "HELD":
        raise BookingError("NOT_HELD", f"booking {booking_id} is {b['status']}, not HELD")
    if datetime.fromisoformat(b["hold_expires_at"]) < now:
        _update(repo, b, {"status": "EXPIRED"})
        raise BookingError("HOLD_EXPIRED", f"the hold on {booking_id} expired; search and hold again")
    _authorize(repo, b, "confirm", approval_id, key, now=now)
    _consume(repo, approval_id, now)
    hist = b.get("history", []) + [{"at": now.isoformat(timespec="seconds"), "action": "CONFIRMED",
                                     "approval_id": approval_id}]
    _update(repo, b, {"status": "CONFIRMED", "confirmed_at": now.isoformat(timespec="seconds"),
                      "approval_id": approval_id, "history": hist})
    return {"booking_id": b["booking_id"], "status": "CONFIRMED", "total": b["total"],
            "currency": b["currency"], "policy_flags": b.get("policy_flags", []), "approval_id": approval_id}


def cancel(repo, booking_id, approval_id, key, now=None) -> dict:
    now = _now(now)
    b = _get(repo, booking_id)
    if b["status"] in ("CANCELLED", "EXPIRED"):
        raise BookingError("ALREADY_CLOSED", f"booking {booking_id} is already {b['status']}")
    _authorize(repo, b, "cancel", approval_id, key, now=now)
    prev = refunds.preview(b, now.date(), "traveler")
    _consume(repo, approval_id, now)
    hist = b.get("history", []) + [{"at": now.isoformat(timespec="seconds"), "action": "CANCELLED",
                                     "approval_id": approval_id, "refund": prev["refund_total"]}]
    _update(repo, b, {"status": "CANCELLED", "history": hist, "refund": prev})
    return {"booking_id": b["booking_id"], "status": "CANCELLED", "refund_total": prev["refund_total"],
            "currency": prev["currency"], "refunds": prev["items"]}


def disruption_view(repo, booking_id) -> dict:
    b = _get(repo, booking_id)
    event = b.get("disruption")
    if not event:
        return {"booking_id": booking_id, "disruption": None,
                "message": "no disruption event on this booking"}
    if event.get("status") != "OPEN":
        return {"booking_id": booking_id, "disruption": event, "message": "the disruption is resolved"}
    traveler = repo.traveler(b["traveler_id"])
    return disruption.replacement_options(b, event, repo.all_flights(), traveler)


def rebook(repo, booking_id, new_flight_id, new_flight_date, approval_id, key, now=None) -> dict:
    now = _now(now)
    b = _get(repo, booking_id)
    if b["status"] != "CONFIRMED":
        raise BookingError("NOT_CONFIRMED", f"booking {booking_id} is {b['status']}, not CONFIRMED")
    params = {"new_flight_id": new_flight_id, "new_flight_date": new_flight_date}
    _authorize(repo, b, "rebook", approval_id, key, params=params, now=now)
    traveler = repo.traveler(b["traveler_id"])
    opts = disruption.replacement_options(b, b["disruption"], repo.all_flights(), traveler)
    opt = disruption.find_option(opts, new_flight_id, new_flight_date)
    old = disruption.flight_item(b)
    f = repo.flight(new_flight_id)
    priced = price_flight(f, new_flight_date, old["cabin"], old.get("passengers", 1), b["currency"])
    # Protected rebooking: the traveler keeps the price already paid; the listed fare is for reference.
    new_item = {**priced, "price": old["price"], "currency": old["currency"], "price_pay": old["price_pay"],
                "listed_fare": priced["price"], "listed_currency": priced["currency"],
                "rebooked_from": {k: old.get(k) for k in ("flight_id", "flight_number", "date", "depart")},
                "cancellation_exposure_pay": 0.0 if priced["refundable"] else old["price_pay"],
                "refundable_amount_pay": old["price_pay"] if priced["refundable"] else 0.0}
    items = [new_item if i["type"] == "flight" else i for i in b["items"]]
    for i in items:
        if i["type"] == "hotel" and opt["hotel_nights_lost"]:
            i["late_arrival_nights"] = opt["hotel_nights_lost"]
    net = D(opt["financials"]["net_additional_expense"])
    total = r2(D(b["total"]) + net)
    _consume(repo, approval_id, now)
    event = {**b["disruption"], "status": "RESOLVED", "resolved_at": now.isoformat(timespec="seconds"),
             "resolution": f"rebooked on {new_flight_id} {day(new_flight_date).isoformat()}"}
    hist = b.get("history", []) + [{"at": now.isoformat(timespec="seconds"), "action": "REBOOKED",
                                     "approval_id": approval_id, "from": old["flight_id"],
                                     "to": new_flight_id, "net_additional_expense": num(net)}]
    _update(repo, b, {"items": items, "total": num(total), "disruption": event, "history": hist,
                      "refundable_amount": num(sum(D(i["refundable_amount_pay"]) for i in items)),
                      "cancellation_exposure": num(sum(D(i["cancellation_exposure_pay"]) for i in items))})
    return {"booking_id": b["booking_id"], "status": "CONFIRMED", "rebooked": True,
            "new_flight": {k: new_item[k] for k in ("flight_id", "flight_number", "airline", "date", "depart",
                                                    "arrive", "arrival_date", "refundable")},
            "hotel_action": opt["hotel_action"], "net_additional_expense": num(net), "total": num(total),
            "currency": b["currency"], "financials": opt["financials"], "approval_id": approval_id}
