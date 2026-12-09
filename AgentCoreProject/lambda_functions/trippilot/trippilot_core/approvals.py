"""Operation-specific approvals.

An approval is created only by the web application's server (a trusted action taken when the traveler
presses Approve), never by an agent tool. It binds one operation on one booking to the exact amount and
details shown to the traveler, expires after a few minutes, can be used once, and is HMAC-signed with a
server-side key, so a record that was not written by the application fails verification.
"""
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone

OPERATIONS = ("confirm", "cancel", "rebook")
DEFAULT_TTL_MIN = 10


class ApprovalError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message

    def as_dict(self):
        return {"error": self.message, "code": self.code}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def digest(details: dict) -> str:
    return hashlib.sha256(canonical(details).encode()).hexdigest()


def _signed_fields(rec: dict) -> dict:
    return {k: rec[k] for k in ("approval_id", "operation", "booking_id", "amount", "currency",
                                "details_digest", "approved_by", "created_at", "expires_at")}


def sign(rec: dict, key: str) -> str:
    return hmac.new(key.encode(), canonical(_signed_fields(rec)).encode(), hashlib.sha256).hexdigest()


def create(operation: str, booking_id: str, amount: float, currency: str, details: dict, approved_by: str,
           key: str, now: datetime | None = None, ttl_minutes: int = DEFAULT_TTL_MIN) -> dict:
    if operation not in OPERATIONS:
        raise ValueError(f"operation must be one of {OPERATIONS}")
    now = now or datetime.now(timezone.utc)
    rec = {
        "approval_id": "APR-" + uuid.uuid4().hex[:10].upper(),
        "operation": operation,
        "booking_id": booking_id,
        "amount": f"{float(amount):.2f}",
        "currency": currency,
        "details": details,
        "details_digest": digest(details),
        "approved_by": approved_by,
        "created_at": now.isoformat(timespec="seconds"),
        "expires_at": (now + timedelta(minutes=ttl_minutes)).isoformat(timespec="seconds"),
        "status": "PENDING",
    }
    rec["signature"] = sign(rec, key)
    return rec


def verify(rec: dict | None, *, operation: str, booking_id: str, amount: float, details: dict,
           key: str, now: datetime | None = None) -> None:
    """Raise ApprovalError unless `rec` authorizes exactly this operation, booking, amount and details."""
    now = now or datetime.now(timezone.utc)
    if not rec:
        raise ApprovalError("APPROVAL_NOT_FOUND", "no approval with that id: the traveler must approve "
                                                  "this operation in the TripPilot app")
    if not hmac.compare_digest(str(rec.get("signature", "")), sign(rec, key)):
        raise ApprovalError("APPROVAL_INVALID", "the approval record failed verification")
    if rec["operation"] != operation:
        raise ApprovalError("APPROVAL_WRONG_OPERATION",
                            f"the approval is for '{rec['operation']}', not '{operation}'")
    if rec["booking_id"] != booking_id:
        raise ApprovalError("APPROVAL_WRONG_BOOKING", "the approval is for a different booking")
    if rec.get("status") != "PENDING":
        raise ApprovalError("APPROVAL_ALREADY_USED", "the approval has already been used")
    if datetime.fromisoformat(rec["expires_at"]) < now:
        raise ApprovalError("APPROVAL_EXPIRED", "the approval expired: ask the traveler to approve again")
    if rec["amount"] != f"{float(amount):.2f}":
        raise ApprovalError("APPROVAL_AMOUNT_MISMATCH",
                            f"the approved amount {rec['amount']} {rec['currency']} does not match the "
                            f"current amount {float(amount):.2f}: ask the traveler to approve again")
    if rec["details_digest"] != digest(details):
        raise ApprovalError("APPROVAL_DETAILS_MISMATCH", "the booking changed since it was approved")
