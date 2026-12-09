"""Mock agent for building the UI before the deployed agent supports the new tools.

It plays the agent's part with fixed rules and works only through LocalTools.call, the same tools the
Lambda will expose. Every number in its replies comes from a tool result, and every tool it calls is
recorded, so the activity summaries reflect real tool execution. It understands:

- a trip request ("Find me an economy flight from DXB to LHR on 2027-03-14 ... for 3 nights ...")
- "Hold the <cheapest|balanced|flexible|recommended> option"
- a question about cancelling or refunds
- a confirmation after the traveller approved in the app ("... Yes, please confirm this booking")
- "cancel my booking BK-..." (works only after the traveller approved the cancellation in the app)
- a simulated disruption ("the airline cancelled the flight on my booking BK-...")
- a rebooking after approval ("Please rebook BK-... onto FL-... on YYYY-MM-DD")

Replies are in English; the UI around them switches language.
"""

import re
from datetime import date

from .prompts import BOOKING_ID_RE, HOTEL_AREAS, city_for_airport, strip_traveller
from .reply import AgentReply


def money(amount, currency):
    return f"{currency} {float(amount):,.2f}"


def day_month(d: date):
    return f"{d.day} {d.strftime('%B')}"


def _terms_flight(item):
    if item.get("refundable"):
        return "Refundable: full refund if you cancel before departure, and changes are free (plus any fare difference)."
    return f"Non-refundable. Changes cost {money(item.get('change_fee', 0), item['currency'])} plus any fare difference."


def _terms_hotel(item):
    until = item.get("free_cancellation_until")
    if until:
        return f"Free cancellation until {day_month(date.fromisoformat(until))}, then non-refundable."
    return "Non-refundable."


class MockAgent:
    def __init__(self, tools):
        self.tools = tools
        self._sessions = {}

    def send(self, prompt: str, traveler_id: str, session_id: str) -> AgentReply:
        state = self._sessions.setdefault(session_id, {})
        calls, results = [], {}

        def call(name, **args):
            result = self.tools.call(name, **args)
            error = result.get("error") if isinstance(result, dict) else None
            calls.append({"name": name, "input": args, "ok": not error, "error": error, "result": result})
            results[name] = result
            return result

        text = strip_traveller(prompt)
        t = text.lower()
        ids = BOOKING_ID_RE.findall(text)
        booking_id = ids[-1] if ids else state.get("booking_id")

        if "rebook" in t and re.search(r"\bFL-[A-Z]{3}-[A-Z]{3}-\d+\b", text):
            reply = self._rebook(call, text, booking_id)
        elif re.search(r"airline cancell?ed|flight (?:was|got) cancell?ed|simulated event", t):
            reply = self._disruption(call, booking_id)
        elif re.search(r"\byes\b", t) and re.search(r"\b(confirm|book)", t):
            reply = self._confirm(call, booking_id)
        elif re.search(r"\bcancel (?:my|the|this) booking\b|\bplease cancel\b", t):
            reply = self._cancel(call, booking_id)
        elif re.search(r"\bhold\b", t):
            reply = self._hold(call, state, traveler_id, t)
        elif re.search(r"\bfrom\s+[a-z]{3}\s+to\s+[a-z]{3}\b", t):
            reply = self._search(call, state, traveler_id, text)
        elif re.search(r"cancel|refund|change|polic", t):
            reply = self._explain(call, booking_id)
        else:
            reply = ("Mock mode understands a trip request, \"Hold the flexible option\", questions about "
                     "cancelling, and the app's approve and disruption buttons.")
        for name in ("hold_booking", "execute_rebooking", "confirm_booking"):
            r = results.get(name)
            if isinstance(r, dict) and r.get("booking_id") and not r.get("error"):
                state["booking_id"] = r["booking_id"]
        return AgentReply(text=reply, tool_calls=calls, results=results)

    # Search and compare.

    def _search(self, call, state, traveler_id, text):
        req = _parse_request(text)
        profile = call("get_traveler_profile", traveler_id=traveler_id)
        if "error" in profile:
            return f"I couldn't read the traveller profile: {profile['error']}"
        if req["depart"] is None:
            return "Which date do you want to fly? Please give it as YYYY-MM-DD."
        result = call("optimize_itinerary", traveler_id=traveler_id, origin=req["origin"] or profile["home_airport"],
                      destination=req["destination"], date=req["depart"].isoformat(), nights=req["nights"],
                      city_code=req["city"], cabin=req["cabin"], area=req["area"],
                      flight_budget=req["flight_budget"], hotel_budget=req["hotel_budget"], trip_budget=req["trip_budget"],
                      require_free_cancellation=req["free_cancellation"])
        state["optimize"], state["request"] = result, req
        if "error" in result:
            return f"I couldn't compare options: {result['error']}"
        if not result["options"]:
            return result.get("message", "I found no options.")
        cur = result["currency"]
        lines = [f"I compared {result['candidates']} flight and hotel pairs for {req['origin'] or profile['home_airport']} → "
                 f"{req['destination']} on {req['depart'].strftime('%A %d %B %Y')}, {req['nights']} nights. "
                 f"Prices are in {cur} at indicative rates.", "",
                 "| Option | Flight | Hotel | Total | Refundable | Exposure | Policy |", "| - | - | - | - | - | - | - |"]
        for label, o in result["options"].items():
            e = o["exposure"]
            policy = "Within policy" if o["policy"]["within_policy"] else "Needs manager approval"
            if not o["policy"]["within_budget"]:
                policy += ", over budget"
            lines.append(f"| {label.title()} | {o['flight']['flight_number']} {o['flight']['depart']}"
                         f"{' non-stop' if o['flight']['stops'] == 0 else ', 1 stop'} | {o['hotel']['name']} | "
                         f"{money(o['total'], cur)} | {money(e['refundable_amount'], cur)} | "
                         f"{money(e['cancellation_exposure'], cur)} | {policy} |")
        pick = "flexible" if (req["refundable_flight"] or req["free_cancellation"]) else "balanced"
        state["recommended"] = pick
        o = result["options"][pick]
        lines += ["", f"I recommend the **{pick}** option: {o['flight']['flight_number']} and {o['hotel']['name']} for "
                      f"{money(o['total'], cur)}. {o['why']}. Open the Comparison view for the details, then hold the "
                      "option you prefer.",
                  "", f"_{result['rates_note']} {result['assumption_note']}_"]
        excluded = [f"{x} (sold out)" for x in result["excluded"]["flights_sold_out"]] + \
                   [f"{x} (full)" for x in result["excluded"]["hotels_full"]]
        if excluded:
            lines.append(f"\nNot offered: {', '.join(excluded)}.")
        return "\n".join(lines)

    # Hold, explain, confirm, cancel.

    def _hold(self, call, state, traveler_id, t):
        result = state.get("optimize")
        if not result or not result.get("options"):
            return "Tell me about the trip first, so I can compare flights and hotels."
        m = re.search(r"\b(cheapest|balanced|flexible|recommended)\b", t)
        label = (m.group(1) if m else "recommended")
        label = state.get("recommended", "flexible") if label == "recommended" else label
        option = result["options"][label]
        req = state["request"]
        booking = call("hold_booking", **option["hold_args"], flight_budget=req["flight_budget"],
                       hotel_budget=req["hotel_budget"], trip_budget=req["trip_budget"])
        if "error" in booking:
            return f"I couldn't hold the {label} option: {booking['error']}."
        policies = call("search_travel_policies", query="refundable fare cancellation change fee hotel free cancellation deadline")
        flight = next(i for i in booking["items"] if i["type"] == "flight")
        hotel = next(i for i in booking["items"] if i["type"] == "hotel")
        cur = booking["currency"]
        lines = [f"I've held the **{label}** option as booking **{booking['booking_id']}**. Nothing has been charged, "
                 "and the hold lasts 24 hours.", "",
                 f"- **Flight:** {option['flight']['flight_number']} {option['flight']['origin']} → "
                 f"{option['flight']['destination']}, {flight['date']}, departs {option['flight']['depart']}, "
                 f"{flight['cabin']}, {money(flight['price'], flight['currency'])}. {_terms_flight(flight)}",
                 f"- **Hotel:** {option['hotel']['name']}, {hotel['check_in']} to {hotel['check_out']}, {hotel['nights']} nights, "
                 f"{money(hotel['price'], hotel['currency'])}. {_terms_hotel(hotel)}",
                 f"- **Total:** {money(booking['total'], cur)} (indicative)"]
        for flag in booking["policy_flags"]:
            lines.append(f"- ⚠️ Outside policy: {flag}. This needs your manager's approval.")
        for flag in booking.get("budget_flags", []):
            lines.append(f"- ⚠️ {flag}.")
        sources = sorted({p["source"].rsplit("/", 1)[-1] for p in policies.get("passages", [])})
        lines += ["", f"Policies checked: {', '.join(sources)}." if sources else "",
                  "To book it, press **Approve and confirm** in the itinerary panel. I can only confirm after the "
                  "app records your approval."]
        return "\n".join(x for x in lines if x is not None)

    def _explain(self, call, booking_id):
        if not booking_id:
            return "Hold an itinerary first, and I'll explain its cancellation terms."
        booking = call("get_booking", booking_id=booking_id)
        if "error" in booking:
            return booking["error"]
        preview = call("preview_refund", booking_id=booking_id)
        call("search_travel_policies", query="cancellation refund non-refundable no-show hotel deadline")
        lines = [f"Cancellation terms for booking **{booking_id}** ({booking['status']}):", ""]
        for i in booking["items"]:
            lines.append(f"- **{i['type'].title()}:** " + (_terms_flight(i) if i["type"] == "flight" else _terms_hotel(i)))
        lines += ["- Cancelling after departure, or not boarding, forfeits the flight fare. A hotel no-show refunds nothing.",
                  "", f"If you cancelled today you'd get back **{money(preview['refund_total'], preview['currency'])}** "
                      f"(indicative)."]
        lines += [f"  - {r['type'].title()}: {money(r['refund'], r['currency'])}. {r['rule']}" for r in preview["items"]]
        return "\n".join(lines)

    def _confirm(self, call, booking_id):
        if not booking_id:
            return "There's no held booking to confirm yet."
        result = call("confirm_booking", booking_id=booking_id)
        if "error" in result:
            if result.get("code", "").startswith(("APPROVAL", "MANAGER")):
                return (f"I can't confirm {booking_id} yet: {result['error']} Press **Approve and confirm** in the "
                        "itinerary panel first.")
            return f"I couldn't confirm {booking_id}: {result['error']}"
        booking = call("get_booking", booking_id=booking_id)
        lines = [f"Booking **{booking_id}** is confirmed: {money(result['total'], result['currency'])} (indicative).", ""]
        for i in booking["items"]:
            lines.append(f"- **{i['type'].title()}:** " + (_terms_flight(i) if i["type"] == "flight" else _terms_hotel(i)))
        return "\n".join(lines)

    def _cancel(self, call, booking_id):
        if not booking_id:
            return "There's no booking to cancel."
        preview = call("preview_refund", booking_id=booking_id)
        result = call("cancel_booking", booking_id=booking_id)
        if "error" in result:
            amount = money(preview.get("refund_total", 0), preview.get("currency", ""))
            return (f"If you cancel {booking_id} today you'd get back {amount} (indicative). I can't cancel it yet: "
                    f"{result['error']}")
        return f"Booking **{booking_id}** is cancelled. Refund: **{money(result['refund_total'], result['currency'])}** (indicative)."

    # Disruption and recovery.

    def _disruption(self, call, booking_id):
        if not booking_id:
            return "Which booking was affected?"
        call("get_booking", booking_id=booking_id)
        plan = call("get_disruption_event", booking_id=booking_id)
        if "error" in plan:
            return plan["error"]
        if not plan.get("event"):
            return plan.get("message", "There's no disruption on this booking.")
        policy = call("search_travel_policies", query="airline cancels flight free rebooking full refund hotel arrival date")
        ev, cur = plan["event"], plan["currency"]
        lines = [f"⚠️ **Simulated event:** the airline cancelled {plan['original_flight']['flight_number']} on "
                 f"{ev['flight_date']} (notified {ev['notified_at_local'].replace('T', ' ')} local time).", "",
                 f"{plan['rule']}"]
        sources = sorted({p["source"].rsplit("/", 1)[-1] for p in policy.get("passages", [])})
        if sources:
            lines.append(f"Source: {', '.join(sources)}.")
        if not plan["options"]:
            lines.append("\nThere's no replacement with seats on this route today or tomorrow.")
        else:
            lines += ["", "| Replacement | Departs | Arrives | Hotel | Fare terms (inventory) | Net additional expense |",
                      "| - | - | - | - | - | - |"]
            for o in plan["options"]:
                terms = "Refundable" if o["fare_terms"]["refundable"] else \
                    f"Non-refundable, change fee {money(o['fare_terms']['change_fee'], o['fare_terms']['currency'])}"
                lines.append(f"| {o['flight_number']} | {o['date']} {o['depart']} | {o['arrival_date']} {o['arrive']} | "
                             f"{o['hotel']['note']} | {terms} | {money(o['costs']['net_additional_expense'], cur)} |")
            best = plan["options"][plan["recommended_index"]]
            lines += ["", f"I recommend **{best['flight_number']}** on {best['date']}: {best['hotel']['note']} "
                          f"The net additional expense is **{money(best['costs']['net_additional_expense'], cur)}**. "
                          "The fare difference and change fee are waived.",
                      f"Alternatively, a full refund returns {money(plan['refund_option']['flight_refund'], plan['refund_option']['flight_refund_currency'])} "
                      f"for the flight, with a net additional expense of {money(plan['refund_option']['costs']['net_additional_expense'], cur)} on the hotel.",
                      "", f"_{plan['options'][0]['fare_terms']['note']}_",
                      "To go ahead, choose the replacement and press **Approve rebooking** in the Disruption recovery view."]
        return "\n".join(lines)

    def _rebook(self, call, text, booking_id):
        m = re.search(r"\b(FL-[A-Z]{3}-[A-Z]{3}-\d+)\b.*?(\d{4}-\d{2}-\d{2})", text)
        if not m or not booking_id:
            return "Which booking, flight and date should I rebook?"
        result = call("execute_rebooking", booking_id=booking_id, flight_id=m.group(1), flight_date=m.group(2))
        if "error" in result:
            return f"I couldn't rebook {booking_id}: {result['error']}"
        booking = call("get_booking", booking_id=booking_id)
        flight = next(i for i in booking["items"] if i["type"] == "flight")
        return "\n".join([
            f"Booking **{booking_id}** is rebooked onto **{flight['flight_id']}** on {flight['date']} and stays "
            f"{booking['status']}.", "",
            f"- Hotel: {result['hotel']['note']}",
            f"- Net additional expense: **{money(result['net_additional_expense'], booking['currency'])}** (indicative)",
            f"- New fare terms: {_terms_flight(flight)}", "", f"_{result['fare_terms']['note']} {result['label']}_"])


def _amount(pattern, text):
    m = re.search(pattern, text, re.IGNORECASE)
    return float(m.group(1).replace(",", "")) if m else 0.0


def _parse_request(text):
    """Read the trip request built by prompts.trip_request_text (or similar wording)."""
    route = re.search(r"\bfrom\s+([a-z]{3})\s+to\s+([a-z]{3})\b", text, re.IGNORECASE)
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", text)
    nights = re.search(r"(\d+)\s+nights?", text, re.IGNORECASE)
    city = re.search(r"hotel in\s+([A-Z]{3})\b", text)
    cabin = re.search(r"\b(economy|business) flight", text, re.IGNORECASE)
    lowered = text.lower()
    destination = route.group(2).upper() if route else ""
    return {"origin": route.group(1).upper() if route else "", "destination": destination,
            "depart": date.fromisoformat(dates[0]) if dates else None,
            "nights": int(nights.group(1)) if nights else 1,
            "city": city.group(1) if city else city_for_airport(destination),
            "area": next((a for a in HOTEL_AREAS[1:] if a.lower() in lowered), "Any"),
            "cabin": cabin.group(1).lower() if cabin else "economy",
            "flight_budget": _amount(r"flight budget is\s+[a-z]{3}\s+([\d,.]+)", text),
            "hotel_budget": _amount(r"hotel budget is\s+[a-z]{3}\s+([\d,.]+)", text),
            "trip_budget": _amount(r"trip budget is\s+[a-z]{3}\s+([\d,.]+)", text),
            "refundable_flight": "refundable flight" in lowered,
            "free_cancellation": "free hotel cancellation" in lowered or "free cancellation" in lowered}
