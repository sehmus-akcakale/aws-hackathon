"""Itinerary optimisation over flight and hotel pairs.

1. Flights: the route, operating on the date's weekday (1 = Monday, as in handler.py), with enough
   seats in the cabin. Hotels: the city, the area if given, at least one room, and free cancellation if
   asked for.
2. Every flight and hotel pair becomes a candidate. Check-in is the flight's arrival date (date plus
   arrive_day_offset), so overnight flights don't pay for an empty first night.
3. Candidates are priced like hold_booking, then checked against the policy and the traveller's budgets.
4. Three options are picked from the candidates that are within policy and budget (falling back to
   within policy, then to all candidates, with the flags shown):
   - cheapest: the lowest total;
   - flexible: the least money lost if cancelled before the hotel deadline, then the lowest total;
   - balanced: the lowest score of 0.4 x price + 0.4 x exposure + 0.2 x stops, each scaled 0 to 1 across
     the candidates, preferring a pair that isn't already cheapest or flexible.
"""

from datetime import date, timedelta

from . import exposure, policy, pricing

WEIGHTS = {"price": 0.4, "exposure": 0.4, "stops": 0.2}


def _day(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def operates(flight, on_date):
    return str(_day(on_date).isoweekday()) in str(flight.get("days", "1234567"))


def flight_summary(f, cabin, on_date, currency):
    c = f["cabins"][cabin]
    arrival = _day(on_date) + timedelta(days=int(f.get("arrive_day_offset", 0)))
    return {"flight_id": f["flight_id"], "flight_number": f["flight_number"], "airline": f["airline"],
            "origin": f["origin"], "destination": f["destination"], "date": _day(on_date).isoformat(),
            "depart": f["depart_time"], "arrive": f["arrive_time"], "arrival_date": arrival.isoformat(),
            "duration_min": f["duration_min"], "stops": f.get("stops", 0), "cabin": cabin,
            "fare": float(c["fare"]), "currency": f["currency"],
            "fare_converted": pricing.convert(c["fare"], f["currency"], currency),
            "refundable": bool(c.get("refundable", False)), "change_fee": c.get("change_fee", 0),
            "baggage_kg": f.get("baggage_kg", {}).get(cabin), "seats_left": int(c.get("seats", 0))}


def hotel_summary(h, check_in, nights, currency):
    fcd = int(h.get("free_cancel_days", 0))
    nightly, total = pricing.hotel_cost(h["nightly_rate"], h["currency"], nights, currency)
    return {"hotel_id": h["hotel_id"], "name": h["name"], "city_code": h["city_code"], "area": h.get("area"),
            "stars": h.get("stars"), "nightly_rate": float(h["nightly_rate"]), "currency": h["currency"],
            "nightly_converted": nightly, "nights": nights, "check_in": check_in.isoformat(),
            "check_out": (check_in + timedelta(days=nights)).isoformat(),
            "stay_total": pricing.stay_total(h["nightly_rate"], nights), "stay_total_converted": total,
            "free_cancellation_until": (check_in - timedelta(days=fcd)).isoformat() if fcd else None,
            "breakfast_included": bool(h.get("breakfast_included", False)),
            "rooms_left": int(h.get("rooms_available", 0))}


def optimize(flights, hotels, traveler, origin, destination, date_, nights, city_code, cabin="economy",
             area=None, budgets=None, require_free_cancellation=False, passengers=1):
    currency = traveler.get("preferred_currency", "USD")
    cabin, nights, on_date = str(cabin).lower(), int(nights), _day(date_)
    origin, destination, city_code = str(origin).upper(), str(destination).upper(), str(city_code).upper()
    excluded = {"flights_sold_out": [], "flights_not_operating": [], "hotels_full": [],
                "hotels_without_free_cancellation": []}

    route = [f for f in flights if f["origin"] == origin and f["destination"] == destination]
    usable_flights = []
    for f in route:
        if not operates(f, on_date):
            excluded["flights_not_operating"].append(f["flight_number"])
        elif cabin not in f.get("cabins", {}) or int(f["cabins"][cabin].get("seats", 0)) < int(passengers):
            excluded["flights_sold_out"].append(f["flight_number"])
        else:
            usable_flights.append(f)

    usable_hotels = []
    for h in hotels:
        if h["city_code"] != city_code or (area and area != "Any" and h.get("area") != area):
            continue
        if int(h.get("rooms_available", 0)) < 1:
            excluded["hotels_full"].append(h["name"])
        elif require_free_cancellation and int(h.get("free_cancel_days", 0)) < 1:
            excluded["hotels_without_free_cancellation"].append(h["name"])
        else:
            usable_hotels.append(h)

    request = {"traveler_id": traveler["traveler_id"], "origin": origin, "destination": destination,
               "date": on_date.isoformat(), "nights": nights, "city_code": city_code, "cabin": cabin,
               "area": area or "Any", "budgets": budgets or {}, "require_free_cancellation": require_free_cancellation,
               "passengers": int(passengers)}
    base = {"request": request, "currency": currency, "indicative": True, "rates_note": pricing.RATES_NOTE,
            "assumption_note": exposure.ASSUMPTION_NOTE, "excluded": excluded,
            "method": "cheapest = lowest total; flexible = least lost if cancelled before the hotel deadline; "
                      "balanced = lowest 0.4 x price + 0.4 x exposure + 0.2 x stops (scaled 0 to 1)"}
    if not usable_flights or not usable_hotels:
        missing = "flights" if not usable_flights else "hotels"
        return {**base, "options": {}, "candidates": 0,
                "message": f"No available {missing} match this request. See `excluded` for why."}

    candidates = []
    for f in usable_flights:
        fs = flight_summary(f, cabin, on_date, currency)
        check_in = _day(fs["arrival_date"])
        for h in usable_hotels:
            hs = hotel_summary(h, check_in, nights, currency)
            total = pricing.add(fs["fare_converted"], hs["stay_total_converted"])
            result = policy.evaluate(traveler, currency, flight=f, cabin=cabin, flight_cost=fs["fare_converted"],
                                     hotel=h, nightly=hs["nightly_converted"], hotel_total=hs["stay_total_converted"],
                                     budgets=budgets)
            exp = exposure.exposure(fs["fare_converted"], fs["refundable"], hs["stay_total_converted"],
                                    hs["free_cancellation_until"])
            candidates.append({
                "flight": fs, "hotel": hs, "total": total, "currency": currency, "policy": result, "exposure": exp,
                "hold_args": {"traveler_id": traveler["traveler_id"], "flight_id": fs["flight_id"],
                              "flight_date": fs["date"], "cabin": cabin, "hotel_id": hs["hotel_id"],
                              "check_in": hs["check_in"], "check_out": hs["check_out"]}})

    pool = ([c for c in candidates if c["policy"]["within_policy"] and c["policy"]["within_budget"]]
            or [c for c in candidates if c["policy"]["within_policy"]] or candidates)

    def key(c):
        return (c["flight"]["flight_id"], c["hotel"]["hotel_id"])

    cheapest = min(pool, key=lambda c: (c["total"], c["flight"]["stops"]))
    flexible = min(pool, key=lambda c: (c["exposure"]["lost_if_cancelled_before_hotel_deadline"], c["total"]))

    def scale(values):
        lo, hi = min(values), max(values)
        return [0.0 if hi == lo else (v - lo) / (hi - lo) for v in values]

    prices = scale([c["total"] for c in pool])
    exposures = scale([c["exposure"]["lost_if_cancelled_before_hotel_deadline"] for c in pool])
    stops = [1.0 if c["flight"]["stops"] else 0.0 for c in pool]
    scored = sorted(((round(WEIGHTS["price"] * p + WEIGHTS["exposure"] * e + WEIGHTS["stops"] * s, 4), c["total"], i)
                     for i, (c, p, e, s) in enumerate(zip(pool, prices, exposures, stops))))
    taken = {key(cheapest), key(flexible)}
    best = next((pool[i] for _, _, i in scored if key(pool[i]) not in taken), pool[scored[0][2]])
    balanced = {**best, "score": next(s for s, _, i in scored if pool[i] is best)}

    reasons = {"cheapest": "Lowest total price", "balanced": "Best mix of price, cancellation exposure and stops",
               "flexible": "Least money lost if plans change"}
    options = {name: {**opt, "label": name, "why": reasons[name]}
               for name, opt in (("cheapest", cheapest), ("balanced", balanced), ("flexible", flexible))}
    return {**base, "options": options, "candidates": len(candidates), "eligible": len(pool),
            "pool": ("within policy and budget" if pool and pool[0]["policy"]["within_policy"] and pool[0]["policy"]["within_budget"]
                     else "within policy" if pool and pool[0]["policy"]["within_policy"] else "all candidates")}
