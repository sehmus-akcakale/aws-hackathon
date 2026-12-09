"""Corporate travel policy and the traveller's own budgets.

Policy rules come from corporate-travel-policy.md: economy means economy on every flight,
business_over_6h allows business only when duration_min is more than 360, and the hotel cap is per room
per night in the traveller's preferred currency (at or below the cap is within policy). Anything outside
policy needs manager approval.

Budgets come from the traveller (flight total, hotel per night, trip total). Going over a budget is a
warning for the traveller, not a policy violation.
"""


def cabin_allowed(cabin, cabin_policy, duration_min):
    if str(cabin).lower() == "economy":
        return True
    return cabin_policy == "business_over_6h" and int(duration_min) > 360


def _flag(code, kind, message):
    return {"code": code, "kind": kind, "message": message}


def evaluate(traveler, currency, *, flight=None, cabin="economy", flight_cost=None, hotel=None,
             nightly=None, hotel_total=None, budgets=None):
    """Policy and budget result for a flight, a hotel, or both.

    flight_cost, nightly and hotel_total are in `currency` (the traveller's preferred currency).
    budgets: {"flight": total, "hotel_per_night": n, "trip": total}; 0 or missing means no budget.
    """
    flags = []
    if flight is not None and not cabin_allowed(cabin, traveler.get("cabin_policy", "economy"), flight["duration_min"]):
        flags.append(_flag("CABIN_NOT_ALLOWED", "policy",
                           f"{cabin} on {flight['flight_id']} is outside the travel policy and needs manager approval"))
    cap = float(traveler.get("hotel_cap_per_night", 0) or 0)
    if hotel is not None and cap and nightly is not None and nightly > cap:
        flags.append(_flag("HOTEL_ABOVE_CAP", "policy",
                           f"{hotel['hotel_id']} at {nightly} {currency} a night is above the {cap} {currency} cap"))

    budgets = budgets or {}
    usage = {}
    trip_total = round(sum(x for x in (flight_cost, hotel_total) if x is not None), 2)
    for key, used, label in (("flight", flight_cost, "Flight"), ("hotel_per_night", nightly, "Hotel per night"),
                             ("trip", trip_total if (flight_cost is not None or hotel_total is not None) else None, "Trip")):
        budget = float(budgets.get(key) or 0)
        if not budget or used is None:
            continue
        usage[key] = {"budget": budget, "used": used, "percent": round(used / budget * 100, 1)}
        if used > budget:
            flags.append(_flag(f"{key.upper()}_OVER_BUDGET", "budget",
                               f"{label} cost {used:,.2f} {currency} is over the {budget:,.2f} {currency} budget"))

    policy_flags = [f for f in flags if f["kind"] == "policy"]
    return {"within_policy": not policy_flags, "needs_manager_approval": bool(policy_flags),
            "within_budget": not any(f["kind"] == "budget" for f in flags), "flags": flags,
            "budget_usage": usage, "currency": currency}
