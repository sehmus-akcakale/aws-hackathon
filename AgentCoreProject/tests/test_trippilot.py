"""Unit tests for the TripPilot rules, on the real seed data, without AWS.

Run: uv run --with pytest pytest AgentCoreProject/tests -q
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "AgentCoreProject" / "lambda_functions" / "trippilot"))

from trippilot_core import approvals, bookings, optimizer, refunds  # noqa: E402
from trippilot_core.approvals import ApprovalError  # noqa: E402
from trippilot_core.bookings import BookingError  # noqa: E402
from trippilot_core.money import convert  # noqa: E402
from trippilot_core.repo import MemoryRepo  # noqa: E402

DATA = ROOT / "future-vision-setup" / "trippilot-extracted"
KEY = "test-signing-key"
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc)  # two weeks before the trip
TRIP = {"traveler_id": "TRV-01", "flight_date": "2027-03-14", "check_in": "2027-03-14",
        "check_out": "2027-03-17"}


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


@pytest.fixture
def repo():
    return MemoryRepo(load("flights.json"), load("hotels.json"), load("travelers.json"))


def held(repo, flight="FL-DXB-LHR-2", hotel="HT-LON-1", **kw):
    return bookings.hold(repo, "TRV-01", flight, TRIP["flight_date"], "economy", hotel, TRIP["check_in"],
                         TRIP["check_out"], now=NOW, **kw)


def approve(repo, booking, op, params=None, now=NOW, **kw):
    amount, ccy, details = bookings.approval_subject(repo, repo.booking(booking["booking_id"]), op, params, now)
    rec = approvals.create(op, booking["booking_id"], amount, ccy, details, "web:TRV-01", KEY, now=now, **kw)
    repo.put_approval(rec)
    return rec


# ---- pricing and normal booking --------------------------------------------------------------------

def test_fx_is_deterministic_half_up():
    assert str(convert(3150, "AED", "USD")) == "857.75"   # 857.745 rounds half up
    assert str(convert(185, "GBP", "USD")) == "234.95"


def test_normal_booking_hold_and_totals(repo):
    b = held(repo)
    assert b["status"] == "HELD"
    assert b["total"] == 1562.60                       # 857.75 + 3 x 234.95
    assert b["currency"] == "USD"
    assert b["policy_flags"] == []
    assert b["cancellation_exposure"] == 0.0           # refundable fare + free-cancel hotel
    assert b["hold_expires_at"] == (NOW + timedelta(hours=24)).isoformat(timespec="seconds")


def test_optimizer_returns_three_profiles(repo):
    t = repo.traveler("TRV-01")
    res = optimizer.optimize(t, repo.all_flights(), repo.all_hotels(), destination="LHR",
                             travel_date="2027-03-14", check_out="2027-03-17", budget=2000)
    profiles = {r["profile"]: r for r in res["recommendations"]}
    assert set(profiles) == {"cheapest", "balanced", "flexible"}
    for r in profiles.values():
        assert r["eligible"] and r["within_policy"] and r["within_budget"]
    # Cheapest eligible: Lionstar AT 433 (1720 AED) + Fleet Lane (129 GBP, non-refundable).
    assert profiles["cheapest"]["flight"]["flight_id"] == "FL-DXB-LHR-4"
    assert profiles["cheapest"]["hotel"]["hotel_id"] == "HT-LON-2"
    # Flexible: the only refundable economy fare (AT 215) and a free-cancellation hotel in policy.
    assert profiles["flexible"]["flight"]["flight_id"] == "FL-DXB-LHR-2"
    assert profiles["flexible"]["cancellation_exposure"] == 0.0
    assert profiles["cheapest"]["total"] <= profiles["balanced"]["total"]
    assert profiles["balanced"]["expected_cost"] <= profiles["cheapest"]["expected_cost"]
    # The Kingsway Grand (395 GBP) is above the 250 USD cap and never recommended.
    assert all(r["hotel"]["hotel_id"] != "HT-LON-3" for r in profiles.values())
    assert res["summary"]["out_of_policy"] > 0


# ---- inventory, policy and budget ------------------------------------------------------------------

def test_insufficient_inventory(repo):
    with pytest.raises(BookingError) as e:
        bookings.hold(repo, "TRV-01", "FL-DXB-LHR-2", "2027-03-14", "economy", passengers=13, now=NOW)
    assert e.value.code == "INSUFFICIENT_INVENTORY"     # 12 economy seats
    with pytest.raises(BookingError) as e:
        bookings.hold(repo, "TRV-01", "FL-DXB-LHR-2", "2027-03-14", "business", now=NOW)
    assert e.value.code == "INSUFFICIENT_INVENTORY"     # business sold out (0 seats)


def test_policy_violations_are_flagged(repo):
    b = bookings.hold(repo, "TRV-01", "FL-DXB-LHR-1", "2027-03-14", "business", "HT-LON-3",
                      "2027-03-14", "2027-03-17", now=NOW)
    codes = " ".join(b["policy_flags"])
    assert "outside the travel policy" in codes          # TRV-01 is economy-only
    assert "above the 250.0 USD nightly cap" in codes    # 395 GBP = 501.65 USD
    assert b["requires_manager_approval"]


def test_budget_violation(repo):
    b = held(repo, budget=1500, budget_currency="USD")
    assert b["budget"]["within_budget"] is False
    assert any("exceeds the trip budget" in f for f in b["policy_flags"])
    t = repo.traveler("TRV-01")
    res = optimizer.optimize(t, repo.all_flights(), repo.all_hotels(), destination="LHR",
                             travel_date="2027-03-14", check_out="2027-03-17", budget=500)
    assert res["summary"]["eligible"] == 0
    assert all(not r["eligible"] for r in res["recommendations"])


# ---- refunds ---------------------------------------------------------------------------------------

def test_refund_calculations(repo):
    b = held(repo, flight="FL-DXB-LHR-4", hotel="HT-LON-1")   # non-refundable fare, hotel free until 12 Mar
    b["status"] = "CONFIRMED"
    early = refunds.preview(b, "2027-03-10")
    assert early["items"][0]["refund"] == 0.0                 # non-refundable fare
    assert early["items"][1]["refund"] == 555.0               # 3 x 185 GBP, before the deadline
    assert early["refund_total"] == 704.85
    late = refunds.preview(b, "2027-03-13")
    assert late["refund_total"] == 0.0                        # after the hotel deadline
    airline = refunds.preview(b, "2027-03-13", "airline_cancelled")
    assert airline["items"][0]["refund"] == 1720.0            # airline cancellation: full fare
    held_b = held(repo)
    assert refunds.preview(held_b, "2027-03-13")["retained_total"] == 0.0


# ---- approvals -------------------------------------------------------------------------------------

def test_unauthorized_confirmation(repo):
    b = held(repo)
    for bad in ("", "APR-FAKE"):
        with pytest.raises(ApprovalError) as e:
            bookings.confirm(repo, b["booking_id"], bad, KEY, now=NOW)
        assert e.value.code == "APPROVAL_NOT_FOUND"
    forged = approve(repo, b, "confirm")
    forged["amount"] = "1.00"                                  # tampered record
    repo.put_approval(forged)
    with pytest.raises(ApprovalError) as e:
        bookings.confirm(repo, b["booking_id"], forged["approval_id"], KEY, now=NOW)
    assert e.value.code == "APPROVAL_INVALID"
    wrong_op = approve(repo, b, "cancel")
    with pytest.raises(ApprovalError) as e:
        bookings.confirm(repo, b["booking_id"], wrong_op["approval_id"], KEY, now=NOW)
    assert e.value.code == "APPROVAL_WRONG_OPERATION"
    assert repo.booking(b["booking_id"])["status"] == "HELD"


def test_expired_approval(repo):
    b = held(repo)
    rec = approve(repo, b, "confirm")
    with pytest.raises(ApprovalError) as e:
        bookings.confirm(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW + timedelta(minutes=11))
    assert e.value.code == "APPROVAL_EXPIRED"


def test_expired_hold(repo):
    b = held(repo)
    rec = approve(repo, b, "confirm", now=NOW + timedelta(hours=25))
    with pytest.raises(BookingError) as e:
        bookings.confirm(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW + timedelta(hours=25))
    assert e.value.code == "HOLD_EXPIRED"


def test_confirm_then_duplicate_confirmation(repo):
    b = held(repo)
    rec = approve(repo, b, "confirm")
    out = bookings.confirm(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW)
    assert out["status"] == "CONFIRMED" and out["total"] == 1562.60
    with pytest.raises(BookingError) as e:
        bookings.confirm(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW)
    assert e.value.code == "ALREADY_CONFIRMED"
    assert repo.approval(rec["approval_id"])["status"] == "USED"


def test_approval_bound_to_amount(repo):
    b = held(repo)
    rec = approve(repo, b, "confirm")
    stored = repo.bookings[b["booking_id"]]
    stored["total"] = 1000.0                                     # price changed after approval
    with pytest.raises(ApprovalError) as e:
        bookings.confirm(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW)
    assert e.value.code == "APPROVAL_AMOUNT_MISMATCH"


def test_cancel_requires_approval_and_refunds(repo):
    b = held(repo)
    bookings.confirm(repo, b["booking_id"], approve(repo, b, "confirm")["approval_id"], KEY, now=NOW)
    with pytest.raises(ApprovalError):
        bookings.cancel(repo, b["booking_id"], "", KEY, now=NOW)
    rec = approve(repo, b, "cancel")
    out = bookings.cancel(repo, b["booking_id"], rec["approval_id"], KEY, now=NOW)
    assert out["status"] == "CANCELLED" and out["refund_total"] == 1562.60


# ---- disruption recovery ---------------------------------------------------------------------------

def test_disruption_recovery(repo):
    from trippilot_core import disruption
    b = held(repo)
    bookings.confirm(repo, b["booking_id"], approve(repo, b, "confirm")["approval_id"], KEY, now=NOW)
    event = disruption.simulate_cancellation(repo.booking(b["booking_id"]), now=NOW)
    assert event["synthetic"] and event["notified_at"] == "2027-03-13T08:20"
    stored = repo.bookings[b["booking_id"]]
    stored["disruption"] = event
    view = bookings.disruption_view(repo, b["booking_id"])
    best = view["options"][0]
    # Same-day replacement that keeps the hotel, no extra cost under the airline-cancellation rule.
    assert best["date"] == "2027-03-14" and best["hotel_preserved"]
    assert best["financials"]["net_additional_expense"] == 0.0
    assert all(o["flight_id"] != "FL-DXB-LHR-2" or o["date"] != "2027-03-14" for o in view["options"])
    with pytest.raises(ApprovalError):
        bookings.rebook(repo, b["booking_id"], best["flight_id"], best["date"], "", KEY, now=NOW)
    rec = approve(repo, b, "rebook", {"new_flight_id": best["flight_id"], "new_flight_date": best["date"]})
    out = bookings.rebook(repo, b["booking_id"], best["flight_id"], best["date"], rec["approval_id"], KEY, now=NOW)
    assert out["rebooked"] and out["hotel_action"] == "keep" and out["total"] == 1562.60
    after = repo.booking(b["booking_id"])
    assert after["disruption"]["status"] == "RESOLVED"
    assert [i for i in after["items"] if i["type"] == "hotel"][0]["hotel_id"] == "HT-LON-1"
    assert after["history"][-1]["action"] == "REBOOKED"
    with pytest.raises(BookingError) as e:                       # the event is resolved now
        approve(repo, b, "rebook", {"new_flight_id": best["flight_id"], "new_flight_date": best["date"]})
    assert e.value.code == "NO_OPEN_DISRUPTION"


def test_next_day_option_reports_lost_hotel_night(repo):
    from trippilot_core import disruption
    b = held(repo)
    b["status"] = "CONFIRMED"
    event = disruption.simulate_cancellation(b, notice_hours=2, now=NOW)   # too late for same-day flights
    view = disruption.replacement_options(b, event, repo.all_flights(), repo.traveler("TRV-01"))
    assert view["options"] and all(o["date"] == "2027-03-15" for o in view["options"])
    assert view["options"][0]["hotel_action"] == "keep_late_arrival"
    assert view["options"][0]["financials"]["unused_hotel_value"] == 234.95


# ---- tool layer ------------------------------------------------------------------------------------

def test_tool_layer_returns_errors_not_exceptions(repo, monkeypatch):
    import handler
    monkeypatch.setitem(handler._state, "repo", repo)
    monkeypatch.setitem(handler._state, "key", KEY)
    b = handler.call("hold_booking", {"traveler_id": "TRV-01", "flight_id": "FL-DXB-LHR-2",
                                      "flight_date": "2027-03-14", "hotel_id": "HT-LON-1",
                                      "check_in": "2027-03-14", "check_out": "2027-03-17"})
    out = handler.call("confirm_booking", {"booking_id": b["booking_id"]})
    assert out["code"] == "APPROVAL_NOT_FOUND"
    opt = handler.call("optimize_itinerary", {"traveler_id": "TRV-01", "destination": "LHR",
                                              "date": "2027-03-14", "check_out": "2027-03-17"})
    assert len(opt["recommendations"]) == 3
    assert handler.call("nope", {})["code"] == "UNKNOWN_TOOL"
