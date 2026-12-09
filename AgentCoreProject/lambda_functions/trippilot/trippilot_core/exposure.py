"""Cancellation exposure and scenario-based expected cost for one flight and hotel pair.

Exposure is the money lost if the traveller cancels a confirmed booking before departure:
- before the hotel's free cancellation deadline: the non-refundable flight fare, plus the stay if the
  hotel rate is non-refundable;
- after the deadline: the non-refundable flight fare plus the whole stay.

Expected cost weighs three scenarios with fixed probabilities. They are workshop assumptions, not
forecasts, and every result says so.
"""

from . import pricing

SCENARIO_PROBABILITIES = {"trip_goes_ahead": 0.85, "cancel_before_hotel_deadline": 0.10,
                          "cancel_after_hotel_deadline": 0.05}
ASSUMPTION_NOTE = ("Expected cost uses fixed workshop assumptions: 85% the trip goes ahead, 10% it is "
                   "cancelled before the hotel deadline, 5% after it. They are not forecasts.")


def exposure(flight_cost, flight_refundable, hotel_total, hotel_free_cancellation_until):
    """All amounts in the traveller's currency (already converted)."""
    flight_lost = 0.0 if flight_refundable else float(flight_cost)
    lost_before = round(flight_lost + (0.0 if hotel_free_cancellation_until else float(hotel_total)), 2)
    lost_after = round(flight_lost + float(hotel_total), 2)
    total = pricing.add(flight_cost, hotel_total)
    p = SCENARIO_PROBABILITIES
    expected = round(p["trip_goes_ahead"] * total + p["cancel_before_hotel_deadline"] * lost_before
                     + p["cancel_after_hotel_deadline"] * lost_after, 2)
    return {"total": total, "refundable_amount": round(total - lost_before, 2),
            "lost_if_cancelled_before_hotel_deadline": lost_before,
            "lost_if_cancelled_after_hotel_deadline": lost_after,
            "cancellation_exposure": lost_after, "expected_cost": expected,
            "probabilities": dict(p), "assumption_note": ASSUMPTION_NOTE}
