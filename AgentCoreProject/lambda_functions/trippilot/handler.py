"""TripPilot tools Lambda, called by the AgentCore Gateway (MCP) with the tool name in the client context.

Domain rules live in trippilot_core; this file wires them to AWS and to the tool names.
AWS clients are created lazily so the module imports without credentials (unit tests).
"""
import os
from datetime import datetime, timezone

import boto3

from trippilot_core import bookings, optimizer, refunds
from trippilot_core.approvals import ApprovalError
from trippilot_core.bookings import BookingError
from trippilot_core.money import FX_NOTE, UnsupportedCurrency, convert, num
from trippilot_core.pricing import day, operates_on, price_flight, price_hotel
from trippilot_core.repo import DynamoRepo, plain

REGION = os.environ.get("AWS_REGION", "us-west-2")
PREFIX = "/app/workshop/trippilot/"
_state = {}


def _ssm():
    if "ssm" not in _state:
        _state["ssm"] = boto3.client("ssm", region_name=REGION)
    return _state["ssm"]


def _param(name, default=None):
    try:
        return _ssm().get_parameter(Name=PREFIX + name)["Parameter"]["Value"]
    except _ssm().exceptions.ParameterNotFound:
        if default is None:
            raise
        return default


def repo():
    if "repo" not in _state:
        names = {k: _param(f"{k}-table") for k in ("flights", "hotels", "travelers", "bookings")}
        names["approvals"] = _param("approvals-table", "workshop-trippilot-approvals")
        _state["repo"] = DynamoRepo(boto3.resource("dynamodb", region_name=REGION), names)
    return _state["repo"]


def signing_key():
    if "key" not in _state:
        _state["key"] = _param("approval-signing-key")
    return _state["key"]


def handler(event, context):
    # The Gateway passes "<target>___<tool>" in the client context; strip the target prefix.
    raw = context.client_context.custom["bedrockAgentCoreToolName"]
    tool = raw.split("___")[-1] if "___" in raw else raw.split("__")[-1]
    return call(tool, event or {})


def call(tool, args):
    fn = TOOLS.get(tool)
    if not fn:
        return {"error": f"unknown tool {tool}", "code": "UNKNOWN_TOOL"}
    try:
        return plain(fn(**args))
    except (BookingError, ApprovalError) as e:
        return e.as_dict()
    except (UnsupportedCurrency, ValueError, TypeError) as e:
        return {"error": str(e), "code": "BAD_REQUEST"}


# ---- existing workshop tools -------------------------------------------------------------------------

def convert_currency(amount, from_currency, to_currency):
    return {"amount": num(convert(amount, from_currency, to_currency)), "currency": str(to_currency).upper(),
            "indicative": True, "note": FX_NOTE}


def search_flights(origin, destination, date, cabin="economy", passengers=1):
    d, cabin, pax = day(date), str(cabin).lower(), int(passengers)
    out = []
    for f in repo().all_flights():
        if f["origin"] != str(origin).upper() or f["destination"] != str(destination).upper():
            continue
        if not operates_on(f, d) or cabin not in (f.get("cabins") or {}):
            continue
        p = price_flight(f, d, cabin, pax, f["currency"])
        out.append({"flight_id": p["flight_id"], "airline": p["airline"], "flight_number": p["flight_number"],
                    "date": p["date"], "depart": p["depart"], "arrive": p["arrive"],
                    "arrive_next_day": p["arrival_date"] != p["date"], "duration_min": p["duration_min"],
                    "stops": p["stops"], "cabin": cabin, "fare_per_person": num(f["cabins"][cabin]["fare"]),
                    "total": p["price"], "currency": p["currency"], "refundable": p["refundable"],
                    "change_fee": p["change_fee"], "baggage_kg": p["baggage_kg"], "seats_left": p["seats_left"],
                    "available": p["available"]})
    out.sort(key=lambda x: (not x["available"], float(convert(x["total"], x["currency"], "USD"))))
    return {"origin": str(origin).upper(), "destination": str(destination).upper(), "date": d.isoformat(),
            "options": out[:6]}


def search_hotels(city_code, check_in, check_out, guests=1, max_nightly_rate=0, currency=""):
    if (day(check_out) - day(check_in)).days <= 0:
        return {"error": "check_out must be after check_in", "code": "BAD_DATES"}
    out = []
    for h in repo().all_hotels():
        if h["city_code"] != str(city_code).upper():
            continue
        if float(max_nightly_rate or 0) > 0:
            cap_ccy = str(currency or h["currency"]).upper()
            if convert(h["nightly_rate"], h["currency"], "USD") > convert(max_nightly_rate, cap_ccy, "USD"):
                continue
        p = price_hotel(h, check_in, check_out, h["currency"])
        out.append({k: p[k] for k in ("hotel_id", "name", "city", "area", "stars", "nightly_rate", "nights",
                                      "currency", "free_cancellation_until", "breakfast_included", "available")}
                   | {"total": p["price"], "refundable": p["free_cancel_days"] > 0,
                      "amenities": h.get("amenities", [])})
    out.sort(key=lambda x: (not x["available"], float(convert(x["total"], x["currency"], "USD"))))
    return {"city_code": str(city_code).upper(), "check_in": day(check_in).isoformat(),
            "check_out": day(check_out).isoformat(), "guests": int(guests), "options": out[:6]}


def get_traveler_profile(traveler_id):
    return repo().traveler(str(traveler_id)) or {"error": f"traveler {traveler_id} not found",
                                                  "code": "TRAVELER_NOT_FOUND"}


def hold_booking(traveler_id, flight_id="", flight_date="", cabin="economy", hotel_id="", check_in="",
                 check_out="", passengers=1, budget=0, budget_currency=""):
    return bookings.hold(repo(), traveler_id, flight_id, flight_date, cabin, hotel_id, check_in, check_out,
                         passengers, budget, budget_currency)


def get_booking(booking_id):
    b = repo().booking(str(booking_id))
    return b or {"error": f"booking {booking_id} not found", "code": "BOOKING_NOT_FOUND"}


def confirm_booking(booking_id, approval_id=""):
    return bookings.confirm(repo(), booking_id, approval_id, signing_key())


def cancel_booking(booking_id, approval_id=""):
    return bookings.cancel(repo(), booking_id, approval_id, signing_key())


# ---- new tools --------------------------------------------------------------------------------------

def optimize_itinerary(traveler_id, destination, date, check_out, origin="", city_code="", check_in="",
                       cabin="economy", passengers=1, budget=0, budget_currency="", area=""):
    traveler = repo().traveler(str(traveler_id))
    if not traveler:
        return {"error": f"traveler {traveler_id} not found", "code": "TRAVELER_NOT_FOUND"}
    return optimizer.optimize(traveler, repo().all_flights(), repo().all_hotels(), destination=destination,
                              travel_date=date, check_out=check_out, origin=origin, city_code=city_code,
                              check_in=check_in or None, cabin=cabin, passengers=passengers, budget=budget,
                              budget_currency=budget_currency, area=area)


def preview_refund(booking_id, as_of="", reason="traveler"):
    b = repo().booking(str(booking_id))
    if not b:
        return {"error": f"booking {booking_id} not found", "code": "BOOKING_NOT_FOUND"}
    return refunds.preview(b, as_of or datetime.now(timezone.utc).date(), reason)


def get_disruption_event(booking_id):
    return bookings.disruption_view(repo(), booking_id)


def execute_rebooking(booking_id, new_flight_id, new_flight_date, approval_id=""):
    return bookings.rebook(repo(), booking_id, new_flight_id, new_flight_date, approval_id, signing_key())


# ---- policy search: Bedrock KB when configured, else keyword search over the policy documents ----------

_STOP = {"the", "and", "for", "what", "when", "with", "are", "can", "does", "how", "about", "from",
         "this", "that", "will", "have", "has", "who", "which", "into", "any", "you", "your", "our"}


def _sections():
    if "sections" not in _state:
        s3 = boto3.client("s3", region_name=REGION)
        account = boto3.client("sts", region_name=REGION).get_caller_identity()["Account"]
        bucket = _param("kb-bucket", f"workshop-trippilot-kb-{account}-{REGION}")
        sections = []
        for obj in s3.list_objects_v2(Bucket=bucket).get("Contents", []):
            if not obj["Key"].endswith(".md"):
                continue
            text = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read().decode("utf-8")
            title, buf = "", []
            for line in text.splitlines() + ["# "]:
                if line.startswith("#"):
                    if "".join(buf).strip():
                        sections.append({"text": (title + "\n" + "\n".join(buf)).strip(),
                                         "source": f"s3://{bucket}/{obj['Key']}"})
                    title, buf = line.lstrip("# ").strip(), []
                else:
                    buf.append(line)
        _state["sections"] = sections
    return _state["sections"]


def keyword_search(query, sections, k=4):
    terms = {w for w in "".join(c if c.isalnum() else " " for c in str(query).lower()).split()
             if len(w) > 2 and w not in _STOP}
    scored = []
    for s in sections:
        low = s["text"].lower()
        score = sum(low.count(t) for t in terms) + 3 * sum(t in low.split("\n", 1)[0] for t in terms)
        if score:
            scored.append((score, s))
    scored.sort(key=lambda x: -x[0])
    return {"passages": [{"text": s["text"][:900], "source": s["source"]} for _, s in scored[:k]],
            "search": "keyword"}


def search_travel_policies(query):
    kb_id = _param("knowledge-base-id", "")
    if not kb_id:
        return keyword_search(query, _sections())
    kb = boto3.client("bedrock-agent-runtime", region_name=REGION)
    res = kb.retrieve(knowledgeBaseId=kb_id, retrievalQuery={"text": str(query)},
                      retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 4}})
    return {"passages": [{"text": r["content"]["text"][:900],
                          "source": r.get("location", {}).get("s3Location", {}).get("uri", "")}
                         for r in res.get("retrievalResults", [])], "search": "knowledge_base"}


TOOLS = {"search_flights": search_flights, "search_hotels": search_hotels,
         "get_traveler_profile": get_traveler_profile, "convert_currency": convert_currency,
         "hold_booking": hold_booking, "confirm_booking": confirm_booking, "cancel_booking": cancel_booking,
         "get_booking": get_booking, "search_travel_policies": search_travel_policies,
         "optimize_itinerary": optimize_itinerary, "preview_refund": preview_refund,
         "get_disruption_event": get_disruption_event, "execute_rebooking": execute_rebooking}
