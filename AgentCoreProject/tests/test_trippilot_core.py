"""Tests for trippilot_core against the real seed data. No AWS needed.

Run from the repo root:  python3 -m unittest discover -s AgentCoreProject/tests -v
"""

import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "AgentCoreProject" / "lambda_functions" / "trippilot"))

from trippilot_core import approvals, bookings, disruption, optimizer, policy, refunds  # noqa: E402
from trippilot_core.store import Catalog, MemoryStore  # noqa: E402

SEED = ROOT / "future-vision-setup" / "trippilot-extracted"
FLIGHTS, HOTELS, TRAVELERS = (json.loads((SEED / n).read_text()) for n in ("flights.json", "hotels.json", "travelers.json"))
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=timezone.utc)

# The demo: TRV-01, DXB -> LHR on Sunday 14 March 2027, 3 nights in central London.
DEMO_HOLD = {"traveler_id": "TRV-01", "flight_id": "FL-DXB-LHR-2", "flight_date": "2027-03-14", "cabin": "economy",
             "hotel_id": "HT-LON-1", "check_in": "2027-03-14", "check_out": "2027-03-17"}


def catalog():
    return Catalog(FLIGHTS, HOTELS, TRAVELERS)


def approve(store, booking_id, operation, quote, now=NOW, **kw):
    return approvals.create(store, booking_id, operation, quote, now, **kw)


def held_booking(store, **overrides):
    return bookings.hold(store, catalog(), **{**DEMO_HOLD, **overrides}, now=NOW)


def confirmed_booking(store, **overrides):
    b = held_booking(store, **overrides)
    approve(store, b["booking_id"], "confirm", approvals.confirm_quote(store.get(b["booking_id"])),
            manager_approved=bool(b["policy_flags"]))
    assert bookings.confirm(store, b["booking_id"], NOW)["status"] == "CONFIRMED"
    return store.get(b["booking_id"])


class OptimizerTests(unittest.TestCase):
    def run_demo(self, **kw):
        args = dict(flights=FLIGHTS, hotels=HOTELS, traveler=catalog().traveler("TRV-01"), origin="DXB",
                    destination="LHR", date_="2027-03-14", nights=3, city_code="LON", area="City centre")
        return optimizer.optimize(**{**args, **kw})

    def test_three_distinct_options_within_policy(self):
        r = self.run_demo(budgets={"hotel_per_night": 250})
        opts = r["options"]
        self.assertEqual(set(opts), {"cheapest", "balanced", "flexible"})
        self.assertEqual(len({(o["flight"]["flight_id"], o["hotel"]["hotel_id"]) for o in opts.values()}), 3)
        self.assertTrue(all(o["policy"]["within_policy"] for o in opts.values()))
        self.assertEqual((opts["cheapest"]["flight"]["flight_number"], opts["cheapest"]["hotel"]["name"], opts["cheapest"]["total"]),
                         ("LS 433", "Fleet Lane Rooms", 959.85))
        flexible = opts["flexible"]
        self.assertEqual((flexible["flight"]["flight_number"], flexible["hotel"]["name"]), ("AT 215", "Thameside Garden Hotel"))
        self.assertEqual(flexible["total"], 1562.60)  # same as hold_booking in the Lambda
        self.assertEqual(flexible["exposure"]["lost_if_cancelled_before_hotel_deadline"], 0.0)
        self.assertEqual(flexible["exposure"]["refundable_amount"], 1562.60)
        self.assertEqual(flexible["exposure"]["cancellation_exposure"], 704.85)  # the hotel after its deadline
        self.assertEqual(flexible["hotel"]["free_cancellation_until"], "2027-03-12")
        self.assertTrue(r["indicative"])

    def test_options_hold_exactly_as_quoted(self):
        store = MemoryStore()
        for o in self.run_demo()["options"].values():
            b = bookings.hold(store, catalog(), **o["hold_args"], now=NOW)
            self.assertEqual(b["total"], o["total"], o["label"])

    def test_sold_out_cabin_is_excluded(self):
        r = self.run_demo(cabin="business", traveler=catalog().traveler("TRV-02"))
        self.assertIn("AT 215", r["excluded"]["flights_sold_out"])
        self.assertNotIn("FL-DXB-LHR-2", [o["flight"]["flight_id"] for o in r["options"].values()])

    def test_not_enough_seats_for_the_party(self):
        r = self.run_demo(passengers=13)
        self.assertIn("AT 215", r["excluded"]["flights_sold_out"])  # 12 economy seats

    def test_full_hotel_and_no_inventory(self):
        # ES 342 (FL-DXB-CDG-2) flies Tue, Thu, Sat and has 0 economy seats; HT-PAR-1 has 0 rooms.
        r = optimizer.optimize(FLIGHTS, HOTELS, catalog().traveler("TRV-01"), "DXB", "CDG", "2027-03-16", 2, "PAR")
        self.assertIn("ES 342", r["excluded"]["flights_sold_out"])
        self.assertTrue(r["excluded"]["hotels_full"])
        r = optimizer.optimize(FLIGHTS, HOTELS, catalog().traveler("TRV-01"), "DXB", "LHR", "2027-03-14", 3, "XXX")
        self.assertEqual(r["options"], {})
        self.assertIn("No available hotels", r["message"])

    def test_budget_too_low_falls_back_and_flags(self):
        r = self.run_demo(budgets={"trip": 500})
        self.assertEqual(r["pool"], "within policy")
        self.assertFalse(r["options"]["cheapest"]["policy"]["within_budget"])

    def test_not_operating_day(self):
        r = self.run_demo(date_="2027-03-15")  # Monday: LS 433 flies 2, 4, 6, 7 only
        self.assertIn("LS 433", r["excluded"]["flights_not_operating"])


class PolicyTests(unittest.TestCase):
    def test_cabin_rule(self):
        self.assertTrue(policy.cabin_allowed("economy", "economy", 100))
        self.assertFalse(policy.cabin_allowed("business", "economy", 700))
        self.assertFalse(policy.cabin_allowed("business", "business_over_6h", 360))  # exactly 6 h doesn't qualify
        self.assertTrue(policy.cabin_allowed("business", "business_over_6h", 361))

    def test_policy_violations_on_hold(self):
        store = MemoryStore()
        b = held_booking(store, cabin="business", flight_id="FL-DXB-LHR-1")
        self.assertEqual(len(b["policy_flags"]), 1)
        self.assertIn("outside the travel policy", b["policy_flags"][0])
        b = held_booking(store, hotel_id="HT-LON-3")  # The Kingsway Grand, GBP 395 = USD 501.65 > 250
        self.assertIn("above the 250.0 USD cap", b["policy_flags"][0])

    def test_budget_violation_is_not_a_policy_violation(self):
        b = held_booking(MemoryStore(), budgets={"trip": 1000, "flight": 500})
        self.assertEqual(b["policy_flags"], [])
        self.assertEqual(len(b["budget_flags"]), 2)
        self.assertEqual(b["budget_usage"]["trip"], {"budget": 1000.0, "used": 1562.6, "percent": 156.3})


class InventoryTests(unittest.TestCase):
    def test_sold_out_and_full(self):
        store = MemoryStore()
        self.assertEqual(held_booking(store, cabin="business")["code"], "SOLD_OUT")  # AT 215 business has 0 seats
        self.assertEqual(held_booking(store, hotel_id="HT-PAR-1")["code"], "FULLY_BOOKED")
        self.assertEqual(held_booking(store, flight_id="FL-DXB-LHR-4", flight_date="2027-03-15")["code"], "NOT_OPERATING")


class RefundTests(unittest.TestCase):
    def test_held_booking_refunds_nothing_because_nothing_was_charged(self):
        b = held_booking(MemoryStore())
        p = refunds.preview(b, "traveler_cancels", "2027-03-05")
        self.assertEqual((p["refund_total"], p["lost_total"]), (0.0, 0.0))

    def test_confirmed_refundable_before_hotel_deadline(self):
        p = refunds.preview(confirmed_booking(MemoryStore()), "traveler_cancels", "2027-03-12")
        self.assertEqual([i["refund"] for i in p["items"]], [3150.0, 555.0])
        self.assertEqual(p["refund_total"], 1562.60)

    def test_after_hotel_deadline(self):
        p = refunds.preview(confirmed_booking(MemoryStore()), "traveler_cancels", "2027-03-13")
        self.assertEqual([i["refund"] for i in p["items"]], [3150.0, 0.0])
        self.assertEqual(p["lost_total"], 704.85)

    def test_non_refundable_fare(self):
        p = refunds.preview(confirmed_booking(MemoryStore(), flight_id="FL-DXB-LHR-1"), "traveler_cancels", "2027-03-05")
        self.assertEqual(p["items"][0]["refund"], 0.0)
        self.assertIn("Non-refundable", p["items"][0]["rule"])

    def test_airline_cancellation_refunds_any_fare(self):
        p = refunds.preview(confirmed_booking(MemoryStore(), flight_id="FL-DXB-LHR-1"), "airline_cancels_flight", "2027-03-14")
        self.assertEqual(p["items"][0]["refund"], 2350.0)

    def test_departure_day_and_no_show_forfeit(self):
        b = confirmed_booking(MemoryStore())
        self.assertEqual(refunds.preview(b, "traveler_cancels", "2027-03-14")["items"][0]["refund"], 0.0)
        self.assertEqual(refunds.preview(b, "no_show", "2027-03-10")["refund_total"], 0.0)

    def test_cancel_with_approval_pays_the_previewed_refund(self):
        store = MemoryStore()
        b = confirmed_booking(store)
        now = datetime(2027, 3, 10, 9, tzinfo=timezone.utc)
        self.assertEqual(bookings.cancel(store, b["booking_id"], now)["code"], "APPROVAL_REQUIRED")
        preview = refunds.preview(store.get(b["booking_id"]), "traveler_cancels", now.date())
        approve(store, b["booking_id"], "cancel", approvals.cancel_quote(store.get(b["booking_id"]), preview), now)
        result = bookings.cancel(store, b["booking_id"], now)
        self.assertEqual((result["status"], result["refund_total"]), ("CANCELLED", 1562.60))
        self.assertEqual(bookings.cancel(store, b["booking_id"], now)["code"], "ALREADY_CLOSED")


class ApprovalTests(unittest.TestCase):
    def test_confirm_needs_an_approval(self):
        store = MemoryStore()
        b = held_booking(store)
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["code"], "APPROVAL_REQUIRED")
        self.assertEqual(store.get(b["booking_id"])["status"], "HELD")

    def test_approval_is_operation_and_booking_specific(self):
        store = MemoryStore()
        b, other = held_booking(store), held_booking(store)
        approve(store, b["booking_id"], "cancel", approvals.confirm_quote(store.get(b["booking_id"])))
        approve(store, other["booking_id"], "confirm", approvals.confirm_quote(store.get(other["booking_id"])))
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["code"], "APPROVAL_REQUIRED")

    def test_expired_approval(self):
        store = MemoryStore()
        b = held_booking(store)
        approve(store, b["booking_id"], "confirm", approvals.confirm_quote(store.get(b["booking_id"])))
        later = NOW + timedelta(minutes=11)
        self.assertEqual(bookings.confirm(store, b["booking_id"], later)["code"], "APPROVAL_EXPIRED")
        self.assertEqual(store.get(b["booking_id"])["status"], "HELD")

    def test_changed_quote_doesnt_match(self):
        store = MemoryStore()
        b = held_booking(store)
        quote = approvals.confirm_quote(store.get(b["booking_id"]))
        approve(store, b["booking_id"], "confirm", {**quote, "total": 1.0})
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["code"], "APPROVAL_MISMATCH")

    def test_duplicate_confirmation(self):
        store = MemoryStore()
        b = held_booking(store)
        approve(store, b["booking_id"], "confirm", approvals.confirm_quote(store.get(b["booking_id"])))
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["status"], "CONFIRMED")
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["code"], "NOT_HELD")
        # The approval itself can't be used twice either, even if the booking were HELD again.
        store.update(b["booking_id"], {"status": "HELD"})
        quote = approvals.confirm_quote(store.get(b["booking_id"]))
        with self.assertRaises(approvals.ApprovalError) as e:
            approvals.consume(store, b["booking_id"], "confirm", quote, NOW)
        self.assertEqual(e.exception.code, "APPROVAL_USED")

    def test_out_of_policy_needs_manager_approval(self):
        store = MemoryStore()
        b = held_booking(store, hotel_id="HT-LON-3")
        quote = approvals.confirm_quote(store.get(b["booking_id"]))
        approve(store, b["booking_id"], "confirm", quote)
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["code"], "MANAGER_APPROVAL_REQUIRED")
        approve(store, b["booking_id"], "confirm", quote, manager_approved=True)
        self.assertEqual(bookings.confirm(store, b["booking_id"], NOW)["status"], "CONFIRMED")

    def test_expired_hold(self):
        store = MemoryStore()
        b = held_booking(store)
        later = NOW + timedelta(hours=25)
        approve(store, b["booking_id"], "confirm", approvals.confirm_quote(store.get(b["booking_id"])), later)
        self.assertEqual(bookings.confirm(store, b["booking_id"], later)["code"], "HOLD_EXPIRED")
        self.assertEqual(store.get(b["booking_id"])["status"], "EXPIRED")


class DisruptionTests(unittest.TestCase):
    def setup_event(self, notice):
        store = MemoryStore()
        b = confirmed_booking(store)
        event = disruption.make_event(b, notice, NOW)
        store.put(event)
        return store, b, event

    def test_same_day_cancellation_loses_the_first_night(self):
        store, b, event = self.setup_event("same_day")
        self.assertTrue(event["synthetic"])
        plan = bookings.recovery(store, FLIGHTS, b["booking_id"])
        self.assertTrue(plan["synthetic"])
        self.assertTrue(all(o["date"] == "2027-03-15" for o in plan["options"]))  # morning flights already left
        best = plan["options"][plan["recommended_index"]]
        self.assertEqual((best["flight_number"], best["arrival_date"]), ("GH 105", "2027-03-15"))
        self.assertEqual(best["hotel"]["nights_missed"], 1)
        self.assertTrue(best["hotel"]["keeps_hotel"])
        self.assertEqual(best["costs"]["net_additional_expense"], 234.95)  # GBP 185 at 1.27
        self.assertEqual((best["costs"]["fare_difference_charged"], best["costs"]["change_fee_charged"]), (0.0, 0.0))
        self.assertEqual(plan["refund_option"]["flight_refund"], 3150.0)
        self.assertEqual(plan["refund_option"]["costs"]["net_additional_expense"], 704.85)  # hotel deadline passed

    def test_two_days_notice_keeps_the_hotel(self):
        store, b, _ = self.setup_event("two_days_before")
        plan = bookings.recovery(store, FLIGHTS, b["booking_id"])
        self.assertTrue(all(o["date"] == "2027-03-14" for o in plan["options"]))
        self.assertTrue(all(o["hotel"]["keeps_hotel"] and o["costs"]["net_additional_expense"] == 0.0 for o in plan["options"]))

    def test_rebooking_needs_approval_and_preserves_the_hotel(self):
        store, b, event = self.setup_event("same_day")
        plan = bookings.recovery(store, FLIGHTS, b["booking_id"])
        best = plan["options"][plan["recommended_index"]]
        self.assertEqual(bookings.rebook(store, FLIGHTS, b["booking_id"], best["flight_id"], best["date"], NOW)["code"],
                         "APPROVAL_REQUIRED")
        self.assertEqual(bookings.rebook(store, FLIGHTS, b["booking_id"], "FL-DXB-LHR-4", "2027-03-20", NOW)["code"],
                         "NOT_AN_OPTION")
        approve(store, b["booking_id"], "rebook", approvals.rebook_quote(b, event, best))
        result = bookings.rebook(store, FLIGHTS, b["booking_id"], best["flight_id"], best["date"], NOW)
        self.assertEqual(result["net_additional_expense"], 234.95)
        after = store.get(b["booking_id"])
        flight = next(i for i in after["items"] if i["type"] == "flight")
        hotel = next(i for i in after["items"] if i["type"] == "hotel")
        self.assertEqual((flight["flight_id"], flight["date"], flight["price"]), ("FL-DXB-LHR-3", "2027-03-15", 3150.0))
        self.assertEqual(flight["rebooked_from"], {"flight_id": "FL-DXB-LHR-2", "date": "2027-03-14"})
        self.assertFalse(flight["refundable"])  # the replacement's inventory terms; the airline decides
        self.assertEqual(hotel["hotel_id"], "HT-LON-1")
        self.assertEqual((after["status"], after["total"], len(after["history"])), ("CONFIRMED", 1562.6, 1))
        # The event is resolved, so the same approval can't rebook again.
        self.assertEqual(bookings.rebook(store, FLIGHTS, b["booking_id"], best["flight_id"], best["date"], NOW)["code"],
                         "NO_DISRUPTION")

    def test_changed_plan_needs_new_approval(self):
        store, b, event = self.setup_event("same_day")
        plan = bookings.recovery(store, FLIGHTS, b["booking_id"])
        first, second = plan["options"][0], plan["options"][1]
        approve(store, b["booking_id"], "rebook", approvals.rebook_quote(b, event, first))
        self.assertEqual(bookings.rebook(store, FLIGHTS, b["booking_id"], second["flight_id"], second["date"], NOW)["code"],
                         "APPROVAL_MISMATCH")


if __name__ == "__main__":
    unittest.main()
