"""Run from the ui folder: .venv/bin/python -m unittest discover -s tests -v"""

import json
import sys
import unittest
from datetime import date
from pathlib import Path

UI_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UI_DIR))

from trippilot_ui.agentcore import AgentCoreBackend, parse_response  # noqa: E402
from trippilot_ui.config import load_settings  # noqa: E402
from trippilot_ui.data import SeedData  # noqa: E402
from trippilot_ui.mock import MockAgent  # noqa: E402
from trippilot_ui.prompts import (CONFIRM_MESSAGE, TripRequest, find_booking_ids, strip_traveller,  # noqa: E402
                                  trip_request_text, with_traveller)

SCENARIO = TripRequest(origin="DXB", destination="LHR", depart=date(2027, 3, 14), nights=3, currency="USD",
                       area="City centre", free_cancellation=True, refundable_flight=True)


class PromptTests(unittest.TestCase):
    def test_trip_request_text(self):
        text = trip_request_text(TripRequest(origin="dxb", destination="lhr", depart=date(2027, 3, 14), nights=3,
                                             currency="USD", flight_budget=1000, hotel_budget=250,
                                             area="City centre", free_cancellation=True))
        self.assertEqual(text, "Find me a flight from DXB to LHR on 2027-03-14 and a hotel in LON (City centre) "
                               "for 3 nights, checking in 2027-03-14 and checking out 2027-03-17. "
                               "My flight budget is USD 1,000 in total. My hotel budget is USD 250 per night. "
                               "I want free hotel cancellation. Show prices in USD.")

    def test_traveller_line_round_trip(self):
        self.assertEqual(with_traveller("Hi", "TRV-01"), "Traveller ID: TRV-01.\nHi")
        self.assertEqual(strip_traveller(with_traveller("Hi", "TRV-01")), "Hi")

    def test_find_booking_ids(self):
        self.assertEqual(find_booking_ids("Held BK-1A2B3C4D, then BK-00FF00AA."), ["BK-1A2B3C4D", "BK-00FF00AA"])
        self.assertEqual(find_booking_ids("BK-1234 and bk-1a2b3c4d"), [])


class ResponseParsingTests(unittest.TestCase):
    def test_json_string(self):  # what main.py returns today
        self.assertEqual(parse_response("application/json", json.dumps("Hello **there**").encode()), "Hello **there**")

    def test_strands_message(self):
        body = {"result": {"role": "assistant", "content": [{"text": "A"}, {"text": "B"}]}}
        self.assertEqual(parse_response("application/json", json.dumps(body).encode()), "AB")

    def test_event_stream(self):
        body = b'data: "Hel"\n\ndata: {"data": "lo"}\n\ndata: {"event": {"metadata": {}}}\n\n'
        self.assertEqual(parse_response("text/event-stream", body), "Hello")

    def test_plain_text(self):
        self.assertEqual(parse_response("text/plain", b"just text"), "just text")

    def test_invoke_payload(self):
        class Body:
            def read(self):
                return b'"ok"'

        class Client:
            def invoke_agent_runtime(self, **kw):
                self.kw = kw
                return {"contentType": "application/json", "response": Body()}

        client = Client()
        reply = AgentCoreBackend("arn:test", "us-west-2", client=client).send("Hi", "TRV-01", "s" * 36)
        self.assertEqual(reply, "ok")
        self.assertEqual(client.kw["runtimeSessionId"], "s" * 36)
        self.assertEqual(json.loads(client.kw["payload"]),
                         {"prompt": "Hi", "actor_id": "TRV-01", "session_id": "s" * 36})


class SettingsTests(unittest.TestCase):
    def test_defaults_to_mock(self):
        self.assertEqual(load_settings({}).backend, "mock")

    def test_agentcore_needs_arn(self):
        with self.assertRaises(ValueError):
            load_settings({"TRIPPILOT_BACKEND": "agentcore"})


class MockScenarioTests(unittest.TestCase):
    """The scope scenario from docs/data-and-policies.md, end to end."""

    def setUp(self):
        self.data = SeedData()
        self.agent = MockAgent(self.data)

    def say(self, text):
        return self.agent.send(with_traveller(text, "TRV-01"), "TRV-01", "session-1")

    def test_scenario(self):
        search = self.say(trip_request_text(SCENARIO))
        self.assertIn("AT 215", search)
        self.assertIn("Thameside Garden Hotel", search)
        self.assertNotIn("Fleet Lane Rooms", search)  # non-refundable, filtered by free cancellation

        self.assertEqual(find_booking_ids(self.say("What happens if I cancel?")), [])

        hold = self.say("Hold the recommended options")
        (booking_id,) = find_booking_ids(hold)
        booking = self.data.get_booking(booking_id)
        self.assertEqual(booking["status"], "HELD")
        self.assertEqual(booking["total"], 1562.60)
        self.assertEqual(booking["currency"], "USD")
        self.assertEqual([i.get("flight_id") or i.get("hotel_id") for i in booking["items"]],
                         ["FL-DXB-LHR-2", "HT-LON-1"])
        self.assertEqual(booking["policy_flags"], [])

        policy = self.say("What happens if my plans change?")
        self.assertIn("Full refund if you cancel before departure", policy)
        self.assertIn("Free cancellation until 12 March", policy)

        self.say("Looks good")  # not an explicit confirmation
        self.assertEqual(booking["status"], "HELD")

        self.say(CONFIRM_MESSAGE)
        self.assertEqual(booking["status"], "CONFIRMED")

    def test_out_of_policy_hotel_is_flagged_and_not_confirmed(self):
        self.say(trip_request_text(SCENARIO))
        booking_id = find_booking_ids(self.say("Hold AT 215 and The Kingsway Grand"))[0]
        booking = self.data.get_booking(booking_id)
        self.assertEqual(len(booking["policy_flags"]), 1)
        self.say(CONFIRM_MESSAGE)
        self.assertEqual(booking["status"], "HELD")


class AppTests(unittest.TestCase):
    """Drives the Streamlit page headlessly in mock mode."""

    def test_full_flow(self):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(str(UI_DIR / "app.py"), default_timeout=30).run()
        self.assertFalse(at.exception)
        self.assertIn("Alex Sample", "".join(m.value for m in at.sidebar.markdown))

        # Form values only apply on submit, so tick "Refundable flight" and press "Plan trip" in one run.
        at.sidebar.checkbox[0].check()
        at.sidebar.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.chat_message), 2)
        self.assertIn("AT 215", at.chat_message[1].markdown[0].value)
        self.assertEqual(len([b for b in at.button if b.label == CONFIRM_MESSAGE]), 0)

        at.chat_input[0].set_value("Hold the recommended options").run()
        self.assertIn("USD 1,562.60", [m.value for m in at.metric])
        (confirm,) = [b for b in at.button if b.label == CONFIRM_MESSAGE]

        confirm.click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("CONFIRMED" in m.value for m in at.markdown))
        self.assertEqual(len([b for b in at.button if b.label == CONFIRM_MESSAGE]), 0)

        session = at.session_state.session_id
        at.sidebar.selectbox[0].select("TRV-02").run()
        self.assertNotEqual(at.session_state.session_id, session)
        self.assertEqual(len(at.chat_message), 0)


if __name__ == "__main__":
    unittest.main()
