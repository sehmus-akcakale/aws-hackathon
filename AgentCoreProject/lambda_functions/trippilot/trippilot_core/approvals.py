"""Operation-specific approvals for confirm, cancel and rebook.

An approval is a record in the bookings table under APPROVAL#<booking_id>#<operation>. Only a trusted
application action creates one: the UI's approve button, which invokes the Lambda directly. No Gateway
tool creates approvals, and the agent's runtime role can't write to DynamoDB, so the agent can't approve
anything itself. handler.py enforces this split.

Each approval is tied to:
- one booking and one operation;
- a SHA-256 hash of the quote the traveller saw (items and total, refund, or replacement plan). If the
  quote changes, the approval no longer matches;
- an expiry 10 minutes after it was created;
- a single use. It is marked USED with a conditional update before the booking changes, so two
  concurrent requests can't both use it.
"""

import hashlib
import json
import uuid
from datetime import datetime, timedelta

from .store import ConditionFailed

OPERATIONS = ("confirm", "cancel", "rebook")
TTL = timedelta(minutes=10)


class ApprovalError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message

    def as_result(self):
        return {"error": self.message, "code": self.code}


def key(booking_id, operation):
    return f"APPROVAL#{booking_id}#{operation}"


def digest(quote):
    return hashlib.sha256(json.dumps(quote, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def confirm_quote(booking):
    return {"booking_id": booking["booking_id"], "items": booking.get("items", []), "total": booking["total"],
            "currency": booking["currency"], "policy_flags": booking.get("policy_flags", [])}


def cancel_quote(booking, refund_preview):
    return {"booking_id": booking["booking_id"], "status": booking["status"],
            "refund_total": refund_preview["refund_total"], "currency": refund_preview["currency"],
            "on_date": refund_preview["on_date"]}


def rebook_quote(booking, event, option):
    return {"booking_id": booking["booking_id"], "event_id": event["event_id"], "flight_id": option["flight_id"],
            "flight_date": option["date"], "net_additional_expense": option["costs"]["net_additional_expense"],
            "currency": option["costs"]["currency"]}


def create(store, booking_id, operation, quote, now, manager_approved=False, approved_by="traveller via TripPilot app"):
    """Called only from the trusted app action. Replaces any earlier approval for the same operation."""
    if operation not in OPERATIONS:
        raise ApprovalError("BAD_OPERATION", f"operation must be one of {', '.join(OPERATIONS)}")
    record = {"booking_id": key(booking_id, operation), "record_type": "approval",
              "approval_id": "APR-" + uuid.uuid4().hex[:12].upper(), "target_booking_id": booking_id,
              "operation": operation, "quote_hash": digest(quote), "quote": quote, "status": "PENDING",
              "manager_approved": bool(manager_approved), "approved_by": approved_by,
              "created_at": now.isoformat(timespec="seconds"), "expires_at": (now + TTL).isoformat(timespec="seconds")}
    store.put(record)
    return record


def consume(store, booking_id, operation, quote, now, require_manager=False):
    """Check the approval and mark it used. Raises ApprovalError if it can't be used."""
    record = store.get(key(booking_id, operation))
    if not record:
        raise ApprovalError("APPROVAL_REQUIRED",
                            f"No approval to {operation} {booking_id}. Ask the traveller to approve it in the TripPilot app.")
    if record["status"] != "PENDING":
        raise ApprovalError("APPROVAL_USED", f"The approval to {operation} {booking_id} has already been used.")
    if datetime.fromisoformat(record["expires_at"]) < now:
        raise ApprovalError("APPROVAL_EXPIRED",
                            f"The approval to {operation} {booking_id} expired. Ask the traveller to approve it again.")
    if record["quote_hash"] != digest(quote):
        raise ApprovalError("APPROVAL_MISMATCH",
                            f"The {operation} details changed after the traveller approved them. Ask them to approve the new details.")
    if require_manager and not record.get("manager_approved"):
        raise ApprovalError("MANAGER_APPROVAL_REQUIRED",
                            f"{booking_id} is outside the travel policy. The approval must confirm the manager agreed.")
    try:
        store.update(record["booking_id"], {"status": "USED", "used_at": now.isoformat(timespec="seconds")},
                     expect={"status": "PENDING"})
    except ConditionFailed:
        raise ApprovalError("APPROVAL_USED", f"The approval to {operation} {booking_id} has already been used.")
    return record
