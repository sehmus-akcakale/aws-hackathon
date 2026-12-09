"""What the agent returns, and the activity summaries built from its tool calls.

The contract with the agent (docs/mvp-plan.md, step 3) is JSON:
    {"text": "...", "tool_calls": [{"name", "input", "ok", "error", "result"}], "results": {"<tool>": <latest result>}}
Summaries are built from the actual tool results, never from the agent's prose.
"""

from dataclasses import dataclass, field

from .i18n import t


@dataclass
class AgentReply:
    text: str
    tool_calls: list = field(default_factory=list)
    results: dict = field(default_factory=dict)


def _money(amount, currency):
    try:
        return f"{currency} {float(amount):,.2f}"
    except (TypeError, ValueError):
        return f"{currency} {amount}"


def summarize(call: dict, result, lang="en") -> str:
    name, args = call.get("name", ""), call.get("input") or {}
    result = result if isinstance(result, dict) else {}
    if call.get("error") or result.get("error"):
        return t("act_error", lang, name=name, error=call.get("error") or result.get("error"))
    try:
        if name == "get_traveler_profile":
            return t("act_get_traveler_profile", lang, id=result.get("traveler_id", args.get("traveler_id", "")))
        if name == "search_flights":
            return t("act_search_flights", lang, n=len(result.get("options", [])), o=result.get("origin", ""),
                     d=result.get("destination", ""), date=result.get("date", ""))
        if name == "search_hotels":
            return t("act_search_hotels", lang, n=len(result.get("options", [])), city=result.get("city_code", ""))
        if name == "convert_currency":
            return t("act_convert_currency", lang, amount=args.get("amount", ""), frm=args.get("from_currency", ""),
                     to=result.get("currency", ""))
        if name == "optimize_itinerary":
            return t("act_optimize_itinerary", lang, n=result.get("candidates", 0), eligible=result.get("eligible", 0))
        if name == "hold_booking":
            return t("act_hold_booking", lang, id=result["booking_id"], total=_money(result["total"], result["currency"]))
        if name == "get_booking":
            return t("act_get_booking", lang, id=result.get("booking_id", ""), status=result.get("status", ""))
        if name == "preview_refund":
            return t("act_preview_refund", lang, id=result.get("booking_id", ""),
                     amount=_money(result.get("refund_total", 0), result.get("currency", "")))
        if name == "confirm_booking":
            return t("act_confirm_booking", lang, id=result.get("booking_id", ""))
        if name == "cancel_booking":
            return t("act_cancel_booking", lang, id=result.get("booking_id", ""),
                     amount=_money(result.get("refund_total", 0), result.get("currency", "")))
        if name == "get_disruption_event":
            return t("act_get_disruption_event", lang, id=result.get("booking_id", ""), n=len(result.get("options", [])))
        if name == "execute_rebooking":
            flight = next((i["flight_id"] for i in result.get("items", []) if i.get("type") == "flight"), "")
            return t("act_execute_rebooking", lang, id=result.get("booking_id", ""), flight=flight)
        if name == "search_travel_policies":
            sources = sorted({p.get("source", "").rsplit("/", 1)[-1] for p in result.get("passages", [])})
            return t("act_search_travel_policies", lang, sources=", ".join(s for s in sources if s) or "–")
    except (KeyError, TypeError):
        pass
    return t("act_generic", lang, name=name)
