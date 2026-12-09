"""TripPilot web UI. Run from the ui folder: .venv/bin/streamlit run app.py (see README.md)."""

import uuid
from datetime import date, datetime

import streamlit as st

from trippilot_ui.config import load_settings
from trippilot_ui.data import SeedData
from trippilot_ui.intake import FIELDS, GREETING, LABELS, Intake, display
from trippilot_ui.mock import MockAgent, day_month, money
from trippilot_ui.prompts import CONFIRM_MESSAGE, find_booking_ids, trip_request_text, with_traveller

st.set_page_config(page_title="TripPilot", page_icon="✈️", layout="wide")

try:
    settings = load_settings()
except ValueError as e:
    st.error(str(e))
    st.stop()


@st.cache_resource
def agentcore_services(runtime_arn: str, region: str):
    from trippilot_ui.agentcore import AgentCoreBackend
    from trippilot_ui.data import DynamoData

    return AgentCoreBackend(runtime_arn, region), DynamoData(region)


def services():
    """(agent, data). Mock services are per browser session, so held bookings don't leak between tabs."""
    if settings.backend == "agentcore":
        return agentcore_services(settings.runtime_arn, settings.region)
    if "mock" not in st.session_state:
        data = SeedData()
        st.session_state.mock = (MockAgent(data), data)
    return st.session_state.mock


agent, data = services()


def new_trip():
    st.session_state.session_id = str(uuid.uuid4())
    st.session_state.messages = [{"role": "assistant", "content": GREETING}]
    st.session_state.intake = Intake()
    st.session_state.booking_id = None


if "session_id" not in st.session_state:
    new_trip()

intake: Intake = st.session_state.intake


def friendly_error(e: Exception) -> str:
    name = type(e).__name__
    text = str(e)
    if name == "NoCredentialsError":
        return "No AWS credentials found. Load the workshop credentials into this shell and restart the UI."
    if "CERTIFICATE_VERIFY_FAILED" in text or name == "SSLError":
        return "TLS check failed. Set AWS_CA_BUNDLE to the Zscaler CA bundle (docs/aws-environment.md)."
    if name in ("ReadTimeoutError", "ConnectTimeoutError"):
        return "The agent took too long to answer. Try again; check the itinerary first, as it may have held a booking."
    if name == "ClientError":
        err = getattr(e, "response", {}).get("Error", {})
        if err.get("Code") == "ExpiredTokenException":
            return "The AWS session token expired. Paste new workshop credentials and restart the UI."
        return f"AWS error {err.get('Code', '')}: {err.get('Message', text)}"
    return f"{name}: {text}"


def say(role: str, content: str):
    st.session_state.messages.append({"role": role, "content": content})
    with st.chat_message(role):
        st.markdown(content)


def ask_agent(prompt: str) -> str:
    traveler_id = intake.answers["traveler_id"]
    with st.spinner("TripPilot is working…"):
        try:
            reply = agent.send(with_traveller(prompt, traveler_id), traveler_id, st.session_state.session_id)
        except Exception as e:  # keep the conversation usable after a failed call
            return f"⚠️ {friendly_error(e)}"
    ids = find_booking_ids(reply)
    if ids:
        st.session_state.booking_id = ids[-1]
    return reply


def handle(prompt: str):
    """Before the trip profile is complete the UI asks the questions; after that the agent answers."""
    with st.chat_message("user"):
        st.markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    if not intake.handed_off:
        try:
            say("assistant", intake.handle(prompt, data.get_traveler))
        except Exception as e:  # usually the traveller lookup (credentials, network)
            say("assistant", f"⚠️ Something went wrong reading your answer. {friendly_error(e)}")
            return
        if not intake.complete:
            return
        request = trip_request_text(intake.trip_request())
        with st.chat_message("assistant"):
            reply = ask_agent(request)
            if reply.startswith("⚠️"):
                reply += "\n\nSend any message to try again."
            else:
                intake.handed_off = True
            with st.expander("Trip request sent to the agent"):
                st.caption(request)
            st.markdown(reply)
        st.session_state.messages.append({"role": "assistant", "content": reply, "request": request})
        return

    with st.chat_message("assistant"):
        reply = ask_agent(prompt)
        st.markdown(reply)
    st.session_state.messages.append({"role": "assistant", "content": reply})


# Main area: chat on the left, itinerary on the right.

chat_col, itinerary_col = st.columns([3, 2], gap="large")

with chat_col:
    st.header("Chat")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            if m.get("request"):
                with st.expander("Trip request sent to the agent"):
                    st.caption(m["request"])
            st.markdown(m["content"])

prompt = st.chat_input("Message TripPilot") or st.session_state.pop("pending_prompt", None)
if prompt:
    with chat_col:
        handle(prompt)


# Sidebar, rendered after the message is handled so it shows the latest answers.

with st.sidebar:
    st.title("✈️ TripPilot")
    st.caption(f"Backend: **{'Mock' if settings.backend == 'mock' else 'AgentCore'}**"
               + ("" if settings.backend == "mock" else f" · {settings.region}"))

    st.subheader("Trip profile")
    with st.container(border=True):
        lines = []
        for f in FIELDS:
            if f in intake.answers:
                lines.append(f"{LABELS[f]}: **{display(f, intake.answers[f], intake.currency)}**")
            elif f == intake.asking:
                lines.append(f"{LABELS[f]}: :orange[asking now]")
            else:
                lines.append(f"{LABELS[f]}: :gray[not answered yet]")
        st.markdown("  \n".join(lines))
        done = len(FIELDS) - len([f for f in FIELDS if f not in intake.answers])
        st.progress(done / len(FIELDS), text=f"{done} of {len(FIELDS)} answered")

    traveler = intake.traveler
    if traveler:
        st.subheader("Company policy")
        cur = traveler.get("preferred_currency", "")
        cabin = {"economy": "Economy only", "business_over_6h": "Business on flights over 6 h"}.get(
            traveler.get("cabin_policy"), traveler.get("cabin_policy"))
        with st.container(border=True):
            st.markdown(
                f"**{traveler.get('name', '')}** · {traveler.get('traveler_id', '')}  \n"
                f"Home airport: **{traveler.get('home_airport', '–')}**  \n"
                f"Currency: **{cur}**  \n"
                f"Cabin policy: **{cabin}**  \n"
                f"Hotel cap: **{money(traveler.get('hotel_cap_per_night', 0), cur)} / night**  \n"
                f"Seat: {traveler.get('seat_preference', '–')}  \n"
                f"Loyalty: {traveler.get('loyalty', '–')}")

    st.button("New trip", on_click=new_trip, width="stretch")


def _fmt_time(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y %H:%M UTC")
    except (TypeError, ValueError):
        return iso or "–"


def _lookup(fn, key):
    try:
        return fn(key) or {}
    except Exception:
        return {}


def render_flight(it):
    f = _lookup(data.get_flight, it.get("flight_id"))
    title = f"{f.get('flight_number', it.get('flight_id'))} · {f.get('origin', '')} → {f.get('destination', '')}"
    st.markdown(f"**✈️ {title}**")
    times = f"{f.get('depart_time', '')}–{f.get('arrive_time', '')}" if f else ""
    terms = ("Refundable, free changes" if it.get("refundable")
             else f"Non-refundable, change fee {money(it.get('change_fee', 0), it.get('currency', ''))}")
    st.markdown(f"{it.get('date', '')} {times} · {str(it.get('cabin', '')).title()}  \n"
                f"{money(it.get('price', 0), it.get('currency', ''))} · {terms}")


def render_hotel(it):
    h = _lookup(data.get_hotel, it.get("hotel_id"))
    st.markdown(f"**🏨 {h.get('name', it.get('hotel_id'))}**" + (f" · {h['area']}" if h.get("area") else ""))
    until = it.get("free_cancellation_until")
    cancel = (f"Free cancellation until {day_month(date.fromisoformat(until))}" if until else "Non-refundable")
    st.markdown(f"{it.get('check_in', '')} → {it.get('check_out', '')} · {it.get('nights', '')} nights  \n"
                f"{money(it.get('price', 0), it.get('currency', ''))} · {cancel}")


STATUS_BADGE = {"HELD": "🟡 HELD", "CONFIRMED": "🟢 CONFIRMED", "CANCELLED": "⚪ CANCELLED", "EXPIRED": "⚪ EXPIRED"}

with itinerary_col:
    head, refresh = st.columns([3, 1])
    head.header("Itinerary")
    refresh.button("Refresh", disabled=not st.session_state.booking_id, width="stretch")
    booking_id = st.session_state.booking_id
    if not booking_id:
        st.caption("Nothing held yet. Held bookings appear here.")
    else:
        try:
            booking = data.get_booking(booking_id)
        except Exception as e:
            booking = None
            st.warning(f"Couldn't load {booking_id}. {friendly_error(e)}")
        if booking is None:
            st.caption(f"Booking {booking_id} not found.")
        else:
            cur = booking.get("currency", "")
            with st.container(border=True):
                status = booking.get("status", "")
                st.markdown(f"**{booking_id}** · {STATUS_BADGE.get(status, status)}")
                for it in booking.get("items", []):
                    st.divider()
                    if it.get("type") == "flight":
                        render_flight(it)
                    else:
                        render_hotel(it)
                st.divider()
                st.metric("Total (indicative)", money(booking.get("total", 0), cur))
                if status == "HELD":
                    st.caption(f"Hold expires {_fmt_time(booking.get('hold_expires_at'))}. Nothing is charged until you confirm.")
            for flag in booking.get("policy_flags", []):
                st.warning(f"Outside policy: {flag}. Needs manager approval.")
            if status == "HELD":
                if st.button(CONFIRM_MESSAGE, type="primary", width="stretch"):
                    st.session_state.pending_prompt = CONFIRM_MESSAGE
                    st.rerun()
