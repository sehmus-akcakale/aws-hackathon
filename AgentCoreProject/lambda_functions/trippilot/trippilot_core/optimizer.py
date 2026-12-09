"""Itinerary optimization over flight x hotel combinations.

Three recommendations come out of the same scored set:
- cheapest: lowest total price;
- flexible: largest refundable amount (ties: lower total);
- balanced: lowest scenario-weighted expected cost (see expected_cost).
Only combinations that are available, inside the travel policy and inside the budget are eligible.
"""
from . import policy
from .money import D, FX_NOTE, convert, num, r2
from .pricing import arrival_date, day, operates_on, price_flight, price_hotel

# Airport to hotel city code, for the airports in the workshop inventory.
AIRPORT_CITY = {"LHR": "LON", "LGW": "LON", "CDG": "PAR", "JFK": "NYC", "DXB": "DXB", "AUH": "AUH",
                "DOH": "DOH", "FRA": "FRA", "IST": "IST", "JED": "JED", "MAD": "MAD", "RUH": "RUH",
                "SIN": "SIN", "AMS": "AMS", "BOM": "BOM", "CAI": "CAI"}

# Planning scenarios for the expected-cost score: assumed rates for business trips, whose dates move
# often. They are assumptions, returned with every result, and callers can override them.
DEFAULT_SCENARIOS = {"trip_proceeds": "0.55", "traveler_cancels": "0.15", "traveler_changes_date": "0.30"}


def expected_cost(total, exposure, change_cost, scenarios: dict) -> tuple:
    """Expected spend: proceeds -> total; cancels (before the hotel deadline) -> the non-refundable
    exposure; changes date -> total plus the change cost."""
    p_go, p_cancel, p_change = (D(scenarios[k]) for k in ("trip_proceeds", "traveler_cancels",
                                                           "traveler_changes_date"))
    total, exposure, change_cost = D(total), D(exposure), D(change_cost)
    parts = {"trip_proceeds": r2(p_go * total), "traveler_cancels": r2(p_cancel * exposure),
             "traveler_changes_date": r2(p_change * (total + change_cost))}
    return r2(sum(parts.values())), {k: num(v) for k, v in parts.items()}


def build_combo(traveler, flight, hotel, travel_date, check_in, check_out, cabin, passengers,
                budget, budget_currency, scenarios):
    pay = traveler.get("preferred_currency", "USD")
    f = price_flight(flight, travel_date, cabin, passengers, pay)
    h = price_hotel(hotel, check_in, check_out, pay)
    total = r2(D(f["price_pay"]) + D(h["price_pay"]))
    exposure = r2(D(f["cancellation_exposure_pay"]) + D(h["cancellation_exposure_pay"]))
    refundable = r2(total - exposure)
    # Changing the date: the flight change fee; a non-refundable hotel stay is lost and rebooked.
    change_cost = D(0) if f["refundable"] else convert(f["change_fee"], f["currency"], pay)
    if not h["free_cancel_days"]:
        change_cost += D(h["price_pay"])
    exp, exp_parts = expected_cost(total, exposure, change_cost, scenarios)
    budget_info = policy.budget_status(total, pay, budget, budget_currency)
    violations = (policy.flight_violations(traveler, f) + policy.hotel_violations(traveler, h)
                  + policy.budget_violations(budget_info))
    issues = []
    if not f["available"]:
        issues.append({"code": "FLIGHT_SOLD_OUT",
                       "message": f"{f['flight_id']} has {f['seats_left']} {f['cabin']} seats left for "
                                  f"{f['passengers']} passenger(s)"})
    if not h["available"]:
        issues.append({"code": "HOTEL_FULL", "message": f"{h['hotel_id']} has no rooms available"})
    if day(f["arrival_date"]) > day(check_in):
        issues.append({"code": "ARRIVES_AFTER_CHECK_IN",
                       "message": f"arrives {f['arrival_date']}, after check-in {h['check_in']}"})
    return {
        "option_id": f"{f['flight_id']}|{f['date']}|{h['hotel_id']}",
        "flight": f,
        "hotel": h,
        "total": num(total),
        "currency": pay,
        "refundable_amount": num(refundable),
        "cancellation_exposure": num(exposure),
        "change_cost": num(change_cost),
        "expected_cost": num(exp),
        "expected_cost_breakdown": exp_parts,
        "budget": budget_info,
        "policy_violations": violations,
        "within_policy": not [v for v in violations if v["code"] != "OVER_BUDGET"],
        "within_budget": budget_info is None or budget_info["within_budget"],
        "availability_issues": issues,
        "eligible": not violations and not issues,
    }


def _pick(combos, key):
    eligible = [c for c in combos if c["eligible"]]
    pool = eligible or combos
    return (min(pool, key=key) if pool else None), bool(eligible)


def optimize(traveler: dict, flights: list, hotels: list, *, destination: str, travel_date, check_out,
             origin: str = "", city_code: str = "", check_in=None, cabin: str = "economy", passengers: int = 1,
             budget=0, budget_currency: str = "", area: str = "", scenarios: dict | None = None,
             max_alternatives: int = 6) -> dict:
    origin = (origin or traveler.get("home_airport", "")).upper()
    destination = destination.upper()
    city = (city_code or AIRPORT_CITY.get(destination, destination)).upper()
    scen = {**DEFAULT_SCENARIOS, **(scenarios or {})}
    d = day(travel_date)
    cabin = str(cabin).lower()
    rejected = {}
    route_flights = [f for f in flights if f["origin"] == origin and f["destination"] == destination]
    usable = []
    for f in route_flights:
        if not operates_on(f, d):
            rejected[f["flight_id"]] = f"does not operate on {d.isoformat()}"
        elif cabin not in (f.get("cabins") or {}):
            rejected[f["flight_id"]] = f"no {cabin} cabin"
        else:
            usable.append(f)
    city_hotels = [h for h in hotels if h["city_code"] == city
                   and (not area or str(h.get("area", "")).lower() == area.lower())]
    combos = []
    for f in usable:
        ci = day(check_in) if check_in else arrival_date(f, d)
        for h in city_hotels:
            if (day(check_out) - ci).days <= 0:
                continue
            combos.append(build_combo(traveler, f, h, d, ci, check_out, cabin, passengers,
                                      budget, budget_currency, scen))
    cheapest, c_ok = _pick(combos, lambda c: (c["total"], c["cancellation_exposure"]))
    flexible, f_ok = _pick(combos, lambda c: (-c["refundable_amount"], c["total"]))
    balanced, b_ok = _pick(combos, lambda c: (c["expected_cost"], c["total"]))

    def card(label, combo, ok, why):
        if not combo:
            return None
        return {"profile": label, "eligible": ok, "why": why, **combo}

    recs = [card("cheapest", cheapest, c_ok, "lowest total price"),
            card("balanced", balanced, b_ok, "lowest expected cost across the planning scenarios"),
            card("flexible", flexible, f_ok, "largest refundable amount if plans change")]
    ranked = sorted(combos, key=lambda c: (not c["eligible"], c["expected_cost"]))
    summary = {
        "combinations_scored": len(combos),
        "eligible": sum(c["eligible"] for c in combos),
        "out_of_policy": sum(not c["within_policy"] for c in combos),
        "over_budget": sum(not c["within_budget"] for c in combos),
        "unavailable": sum(bool(c["availability_issues"]) for c in combos),
    }
    return {
        "traveler_id": traveler["traveler_id"],
        "route": f"{origin}-{destination}",
        "date": d.isoformat(),
        "city_code": city,
        "check_out": day(check_out).isoformat(),
        "cabin": cabin,
        "passengers": int(passengers),
        "currency": traveler.get("preferred_currency", "USD"),
        "recommendations": [r for r in recs if r],
        "alternatives": [{"option_id": c["option_id"], "flight": c["flight"]["flight_number"],
                          "hotel": c["hotel"]["name"], "total": c["total"],
                          "refundable_amount": c["refundable_amount"],
                          "cancellation_exposure": c["cancellation_exposure"],
                          "expected_cost": c["expected_cost"], "eligible": c["eligible"],
                          "issues": [v["code"] for v in c["policy_violations"] + c["availability_issues"]]}
                         for c in ranked[:max_alternatives]],
        "summary": summary,
        "flights_not_considered": rejected,
        "assumptions": {"scenarios": {k: float(v) for k, v in scen.items()}, "fx": FX_NOTE,
                        "expected_cost": "proceeds: total; cancels before the hotel deadline: non-refundable "
                                         "exposure; changes date: total + change fee (+ a non-refundable "
                                         "hotel stay)"},
    }
