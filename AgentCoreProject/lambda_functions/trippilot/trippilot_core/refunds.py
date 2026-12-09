"""Refund calculation for a booking, without changing it.

reason:
- "traveler": normal fare and hotel terms.
- "airline_cancelled": the airline cancelled the flight, so the flight is refunded in full on any fare
  (disruption-and-rebooking.md); the hotel keeps its own terms.
A HELD booking was never charged, so nothing is refunded and nothing is lost.
"""
from .money import D, convert, num, r2
from .pricing import day

REASONS = ("traveler", "airline_cancelled")


def flight_refund(item: dict, as_of, reason: str) -> tuple[str, object]:
    paid = D(item["price"])
    if reason == "airline_cancelled":
        return "airline cancelled the flight: full refund on any fare", paid
    if day(as_of) >= day(item["date"]):
        return "on or after the departure date (no-show): the fare is forfeited", D(0)
    if item.get("refundable"):
        return "refundable fare cancelled before departure: full refund", paid
    return "non-refundable fare: no refund", D(0)


def hotel_refund(item: dict, as_of) -> tuple[str, object]:
    paid = D(item["price"])
    until = item.get("free_cancellation_until")
    if not until:
        return "non-refundable rate: no refund", D(0)
    if day(as_of) <= day(until):
        return f"on or before the free-cancellation deadline {until}: full refund", paid
    return f"after the free-cancellation deadline {until}: no refund", D(0)


def preview(booking: dict, as_of, reason: str = "traveler") -> dict:
    if reason not in REASONS:
        raise ValueError(f"reason must be one of {REASONS}")
    pay = booking.get("currency", "USD")
    status = booking.get("status")
    lines, refund_total, retained_total = [], D(0), D(0)
    for it in booking.get("items", []):
        paid_pay = convert(it["price"], it["currency"], pay)
        if status == "HELD":
            rule, refund = "held, never charged: the hold is released at no cost", D(it["price"])
        elif it["type"] == "flight":
            rule, refund = flight_refund(it, as_of, reason)
        else:
            rule, refund = hotel_refund(it, as_of)
        refund_pay = convert(refund, it["currency"], pay)
        retained_pay = r2(paid_pay - refund_pay) if status != "HELD" else D(0)
        refund_total += refund_pay if status != "HELD" else 0
        retained_total += retained_pay
        lines.append({"type": it["type"], "id": it.get("flight_id") or it.get("hotel_id"),
                      "paid": num(it["price"]), "currency": it["currency"], "rule": rule,
                      "refund": num(refund) if status != "HELD" else 0.0,
                      "refund_pay": num(refund_pay) if status != "HELD" else 0.0,
                      "retained_pay": num(retained_pay)})
    return {"booking_id": booking["booking_id"], "status": status, "as_of": day(as_of).isoformat(),
            "reason": reason, "items": lines, "refund_total": num(refund_total),
            "retained_total": num(retained_total), "currency": pay,
            "note": "Preview only: nothing has been cancelled. Converted amounts are indicative."}
