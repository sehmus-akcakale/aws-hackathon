"""TripPilot web app: serves the dashboard and a small API, behind a Lambda Function URL.

This is the trusted application layer. Only here are approvals created (when the traveler presses
Approve) and synthetic disruption events simulated; the agent can neither create nor alter them.
"""
import base64
import json
import mimetypes
import os
import uuid
from pathlib import Path

import boto3
from botocore.config import Config

from trippilot_core import approvals, bookings, disruption
from trippilot_core.approvals import ApprovalError
from trippilot_core.bookings import BookingError
from trippilot_core.repo import DynamoRepo, plain

REGION = os.environ.get("AWS_REGION", "us-west-2")
PREFIX = "/app/workshop/trippilot/"
RUNTIME_ARN = os.environ.get("AGENT_RUNTIME_ARN", "")
TRAVELER_ID = os.environ.get("DEMO_TRAVELER_ID", "TRV-01")
STATIC = Path(__file__).parent / "static"
_state = {}


def _param(name, default=None):
    ssm = _state.setdefault("ssm", boto3.client("ssm", region_name=REGION))
    try:
        return ssm.get_parameter(Name=PREFIX + name)["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound:
        if default is None:
            raise
        return default


def repo():
    if "repo" not in _state:
        names = {k: _param(f"{k}-table") for k in ("flights", "hotels", "travelers", "bookings")}
        names["approvals"] = _param("approvals-table", "workshop-trippilot-approvals")
        _state["repo"] = DynamoRepo(boto3.resource("dynamodb", region_name=REGION), names)
    return _state["repo"]


def agentcore():
    if "agentcore" not in _state:
        _state["agentcore"] = boto3.client("bedrock-agentcore", region_name=REGION,
                                           config=Config(read_timeout=600, retries={"max_attempts": 1}))
    return _state["agentcore"]


def respond(status, body, ctype="application/json"):
    if ctype == "application/json":
        body = json.dumps(plain(body))
    return {"statusCode": status, "headers": {"content-type": ctype, "cache-control": "no-store"}, "body": body}


def _authorized(event):
    expected = _param("web-access-key", "")
    given = (event.get("headers") or {}).get("x-demo-key", "")
    return not expected or given == expected


def handler(event, context):
    http = event.get("requestContext", {}).get("http", {})
    method, path = http.get("method", "GET"), event.get("rawPath", "/")
    if not path.startswith("/api/"):
        return static(path)
    if not _authorized(event):
        return respond(401, {"error": "access key required"})
    body = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()
    data = json.loads(body or "{}")
    qs = event.get("queryStringParameters") or {}
    try:
        route = ROUTES.get((method, path))
        if not route:
            return respond(404, {"error": "not found"})
        return respond(200, route(data, qs))
    except (BookingError, ApprovalError) as e:
        return respond(409, e.as_dict())
    except ValueError as e:
        return respond(400, {"error": str(e)})


def static(path):
    name = "index.html" if path in ("/", "") else path.lstrip("/")
    f = (STATIC / name).resolve()
    if STATIC.resolve() not in f.parents or not f.is_file():
        return respond(404, "not found", "text/plain")
    ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript",):
        return respond(200, f.read_text(encoding="utf-8"), ctype + "; charset=utf-8")
    return {"statusCode": 200, "headers": {"content-type": ctype}, "isBase64Encoded": True,
            "body": base64.b64encode(f.read_bytes()).decode()}


# ---- API -------------------------------------------------------------------------------------------

def api_config(data, qs):
    t = repo().traveler(TRAVELER_ID)
    return {"traveler": t, "session_id": f"trippilot-{TRAVELER_ID}-{uuid.uuid4()}"}


def api_chat(data, qs):
    session_id = data.get("session_id") or f"trippilot-{TRAVELER_ID}-{uuid.uuid4()}"
    payload = {"prompt": str(data.get("message", ""))[:4000], "actor_id": TRAVELER_ID}
    resp = agentcore().invoke_agent_runtime(agentRuntimeArn=RUNTIME_ARN, runtimeSessionId=session_id,
                                            payload=json.dumps(payload).encode(), qualifier="DEFAULT")
    raw = resp["response"].read().decode()
    try:
        out = json.loads(raw)
    except ValueError:
        out = {"reply": raw, "tool_calls": []}
    if isinstance(out, str):
        out = {"reply": out, "tool_calls": []}
    out["session_id"] = session_id
    return out


def api_booking(data, qs):
    b = repo().booking(qs.get("id", ""))
    if not b or b.get("traveler_id") != TRAVELER_ID:
        raise BookingError("BOOKING_NOT_FOUND", "booking not found")
    return b


def api_approve(data, qs):
    """The traveler pressed Approve on the amount shown. Bind the approval to that exact amount."""
    b = api_booking(data, {"id": data.get("booking_id", "")})
    op = data.get("operation", "")
    amount, currency, details = bookings.approval_subject(repo(), b, op, data.get("params") or {})
    shown = data.get("shown_amount")
    if shown is not None and f"{float(shown):.2f}" != f"{float(amount):.2f}":
        raise ApprovalError("APPROVAL_AMOUNT_MISMATCH", "the amount changed; review it again before approving")
    rec = approvals.create(op, b["booking_id"], amount, currency, details, f"web:{TRAVELER_ID}",
                           _param("approval-signing-key"))
    repo().put_approval(rec)
    return {k: rec[k] for k in ("approval_id", "operation", "booking_id", "amount", "currency", "details",
                                "expires_at")}


def api_quote(data, qs):
    """What the traveler is about to approve, computed by the server, not by the agent."""
    b = api_booking(data, {"id": data.get("booking_id", "")})
    amount, currency, details = bookings.approval_subject(repo(), b, data.get("operation", ""),
                                                          data.get("params") or {})
    return {"amount": amount, "currency": currency, "details": details, "booking": b}


def api_disrupt(data, qs):
    b = api_booking(data, {"id": data.get("booking_id", "")})
    event = disruption.simulate_cancellation(b, notice_hours=int(data.get("notice_hours", 30)))
    repo().update_booking(b["booking_id"], b.get("version", 1), {"disruption": event})
    return event


ROUTES = {("GET", "/api/config"): api_config, ("POST", "/api/chat"): api_chat,
          ("GET", "/api/booking"): api_booking, ("POST", "/api/quote"): api_quote,
          ("POST", "/api/approvals"): api_approve, ("POST", "/api/disruptions"): api_disrupt}
