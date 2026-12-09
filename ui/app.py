"""TripPilot web UI. Run with: streamlit run ui/app.py  (see ui/README.md and docs/ui-spec.md)."""

import uuid
from datetime import date, datetime, timedelta

import streamlit as st

from trippilot_ui.config import TRAVELER_IDS, load_settings
from trippilot_ui.data import SeedData
from trippilot_ui.mock import MockAgent, day_month, money
from trippilot_ui.prompts import (CONFIRM_MESSAGE, HOTEL_AREAS, TripRequest, find_booking_ids,
                                  trip_request_text, with_traveller)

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
    st.session_state.messages = []
    st.session_state.booking_id = None


if "session_id" not in st.session_state:
    new_trip()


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


@st.cache_data(ttl=300, show_spinner=False)
def _cached_traveler(traveler_id: str, backend: str):
    return data.get_traveler(traveler_id)


def load_traveler(traveler_id: str):
    try:
        return _cached_traveler(traveler_id, settings.backend), None
    except Exception as e:  # shown in the sidebar instead of breaking the page
        return None, friendly_error(e)


# Sidebar: traveller, profile card, trip form.

with st.sidebar:
    st.title("✈️ TripPilot")
    st.caption(f"Backend: **{'Mock' if settings.backend == 'mock' else 'AgentCore'}**"
               + ("" if settings.backend == "mock" else f" · {settings.region}"))

    traveler_id = st.selectbox("Traveller", TRAVELER_IDS, key="traveler_id", on_change=new_trip,
                               help="Demo selector, not a login. Changing it starts a new trip.")
    traveler, profile_error = load_traveler(traveler_id)
    currency = (traveler or {}).get("preferred_currency", "USD")

    with st.container(border=True):
        if profile_error:
            st.warning(f"Couldn't load the profile. {profile_error}")
        elif not traveler:
            st.warning(f"Traveller {traveler_id} not found.")
        else:
            st.markdown(f"**{traveler['name']}** · {traveler_id}")
            cabin = {"economy": "Economy only", "business_over_6h": "Business on flights over 6 h"}.get(
                traveler.get("cabin_policy"), traveler.get("cabin_policy"))
            st.markdown(
                f"Home airport: **{traveler.get('home_airport')}**  \n"
                f"Currency: **{currency}**  \n"
                f"Cabin policy: **{cabin}**  \n"
                f"Hotel cap: **{money(traveler.get('hotel_cap_per_night', 0), currency)} / night**  \n"
                f"Seat: {traveler.get('seat_preference', '–')}  \n"
                f"Loyalty: {traveler.get('loyalty', '–')}")

    st.subheader("Plan a trip")
    with st.form("trip"):
        c1, c2 = st.columns(2)
        origin = c1.text_input("From", value=(traveler or {}).get("home_airport", "DXB"), max_chars=3)
        destination = c2.text_input("To", value="LHR", max_chars=3)
        depart = st.date_input("Depart", value=date(2027, 3, 14), min_value=date.today())
        nights = st.number_input("Nights", min_value=1, max_value=30, value=3)
        flight_budget = st.number_input(f"Flight budget, total ({currency})", min_value=0, value=0, step=100,
                                        help="0 means no budget")
        hotel_budget = st.number_input(f"Hotel budget per night ({currency})", min_value=0, value=0, step=10,
                                       help="0 means no budget. The company cap still applies.")
        area = st.selectbox("Hotel area", HOTEL_AREAS, index=1)
        refundable = st.checkbox("Refundable flight")
        free_cancel = st.checkbox("Free hotel cancellation", value=True)
        if st.form_submit_button("Plan trip", type="primary", width="stretch"):
            if len(origin.strip()) != 3 or len(destination.strip()) != 3:
                st.error("Use 3-letter airport codes, for example DXB and LHR.")
            else:
                st.session_state.pending_prompt = trip_request_text(TripRequest(
                    origin=origin, destination=destination, depart=depart, nights=int(nights), currency=currency,
                    flight_budget=float(flight_budget), hotel_budget=float(hotel_budget), area=area,
                    free_cancellation=free_cancel, refundable_flight=refundable))

    st.button("New trip", on_click=new_trip, width="stretch")


# Main area: chat on the left, itinerary on the right.

chat_col, itinerary_col = st.columns([3, 2], gap="large")

with chat_col:
    st.header("Chat")
    if not st.session_state.messages:
        st.info("Fill in the trip form and press **Plan trip**, or ask TripPilot in the chat below.")
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

prompt = st.chat_input("Message TripPilot") or st.session_state.pop("pending_prompt", None)

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with chat_col:
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("TripPilot is working…"):
                try:
                    reply = agent.send(with_traveller(prompt, traveler_id), traveler_id,
                                       st.session_state.session_id)
                except Exception as e:  # keep the conversation usable after a failed call
                    reply = f"⚠️ {friendly_error(e)}"
            st.markdown(reply)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    ids = find_booking_ids(reply)
    if ids:
        st.session_state.booking_id = ids[-1]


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
