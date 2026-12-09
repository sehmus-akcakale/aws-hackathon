"""Corporate travel policy (corporate-travel-policy.md) and trip budget checks."""
from .money import D, convert, num


def flight_violations(traveler: dict, priced_flight: dict) -> list[dict]:
    cabin = priced_flight["cabin"]
    policy = traveler.get("cabin_policy", "economy")
    if cabin == "economy":
        return []
    if policy == "business_over_6h" and priced_flight["duration_min"] > 360:
        return []
    rule = ("business is allowed only on flights over 6 hours (360 min)" if policy == "business_over_6h"
            else "the policy allows economy only")
    return [{"code": "CABIN_OUT_OF_POLICY",
             "message": f"{cabin} on {priced_flight['flight_id']} is outside the travel policy ({rule}); "
                        f"it needs manager approval"}]


def hotel_violations(traveler: dict, priced_hotel: dict) -> list[dict]:
    cap = D(traveler.get("hotel_cap_per_night", 0) or 0)
    pay = traveler.get("preferred_currency", "USD")
    nightly = convert(priced_hotel["nightly_rate"], priced_hotel["currency"], pay)
    if cap and nightly > cap:
        return [{"code": "HOTEL_ABOVE_CAP",
                 "message": f"{priced_hotel['hotel_id']} at {num(nightly)} {pay} a night (indicative) is above "
                            f"the {num(cap)} {pay} nightly cap; it needs manager approval"}]
    return []


def budget_status(total_pay, pay_currency: str, budget, budget_currency: str | None) -> dict | None:
    """None when no budget was given. Otherwise usage in the pay currency."""
    if not budget or D(budget) <= 0:
        return None
    b_ccy = (budget_currency or pay_currency).upper()
    budget_pay = convert(budget, b_ccy, pay_currency)
    total = D(total_pay)
    return {
        "budget": num(budget_pay),
        "currency": pay_currency,
        "used": num(total),
        "remaining": num(budget_pay - total),
        "usage_pct": float(round(total / budget_pay * 100, 1)) if budget_pay else None,
        "within_budget": total <= budget_pay,
    }


def budget_violations(status: dict | None) -> list[dict]:
    if status and not status["within_budget"]:
        return [{"code": "OVER_BUDGET",
                 "message": f"total {status['used']} {status['currency']} exceeds the trip budget of "
                            f"{status['budget']} {status['currency']} by {-status['remaining']}"}]
    return []
