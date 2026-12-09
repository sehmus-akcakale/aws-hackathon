# TripPilot web UI spec

The web UI is the client box in `trippilot-architecture.drawio`: a Streamlit app on a laptop that talks to `TripPilotAgent` through `InvokeAgentRuntime`. The traveller plans a trip in a chat. The agent does the searching, the policy checks and the bookings. The UI shows the conversation, the traveller's profile and the current itinerary, and makes the confirmation steps clear.

The flow and the data are described in [scope.md](scope.md) and [data-and-policies.md](data-and-policies.md). Account and connection details are in [aws-environment.md](aws-environment.md).

## MVP

The MVP covers one trip from start to final confirmation. Each step is a turn in the chat, and the agent's reply for that step must contain what the "UI shows" column lists.

| # | Step | The traveller | The agent (tools) | The UI shows |
| - | - | - | - | - |
| 1 | Read traveller profile | Picks a traveller and asks for a trip, e.g. "I need to be in London for a Monday meeting" | `get_traveler_profile` | Profile card: home airport (default origin), destination from the request, cabin policy, hotel cap per night, preferred currency, seat and loyalty |
| 2 | Search flights | Gives or confirms the travel date | `search_flights`, `convert_currency` | Flight options with flight number, times, stops, fare in the original currency and the preferred currency (labelled "indicative"), refundable or not, change fee, baggage, and whether it's within the cabin policy |
| 3 | Find hotels | Gives the number of nights and the area, and says whether free cancellation matters | Hotel search (tool name not known yet), `convert_currency` | Hotel options with name, area, stars, nightly rate in both currencies, stay total, within or above the cap, and the free cancellation deadline as a date or "Non-refundable" |
| 4 | Confirm flight and hotel | Picks one flight and one hotel | `hold_booking` | Itinerary panel: flight, dates, cabin, hotel, nights, total in the preferred currency, policy status, booking status HELD and the hold expiry time |
| 5 | Explain cancellation policy | Asks what happens if plans change, or the agent explains it unprompted | `search_travel_policies` | The flight refund rule and change fee in plain words, and the hotel free cancellation deadline, e.g. "Full refund before departure. Free hotel cancellation until 12 March." |
| 6 | Final confirmation | Types or clicks "Yes, please confirm this booking" | Booking confirmation (tool name not known yet), `get_booking` | The agent first restates flight, dates, cabin, hotel, total, refundability and cancellation deadline. After the traveller confirms, the itinerary panel shows status CONFIRMED and the booking ID |

### Screen layout

- **Sidebar**
  - Traveller picker: TRV-01 to TRV-04. Changing the traveller starts a new session.
  - Profile card for the selected traveller (step 1).
  - "New trip" button that clears the chat and starts a new session.
  - Backend indicator: "Mock" or "AgentCore".
- **Main area:** the chat. Agent replies render as Markdown, so the agent can return flight and hotel options as tables.
- **Itinerary panel** (right column or below the chat): empty until step 4, then the held itinerary (step 4) and the confirmed booking (step 6).
- **Confirmation button:** shown only while a HELD itinerary exists. It sends the message "Yes, please confirm this booking" into the chat. The traveller can also type it. The UI never confirms a booking on its own; the agent decides based on the message, as the corporate travel policy requires.

### Backends

The UI has two backends, chosen with an environment variable.

- **Mock:** scripted replies for the TRV-01 London scenario in [data-and-policies.md](data-and-policies.md#worked-example-the-scope-scenario-against-the-real-data). It needs no AWS access, so the UI and the demo can be built before the agent is deployed.
- **AgentCore:** calls `InvokeAgentRuntime` with boto3 (`bedrock-agentcore` client).

### Calling the agent

| Item | Value |
| - | - |
| API | `InvokeAgentRuntime`, SigV4 with the workshop credentials |
| `agentRuntimeArn` | From configuration. The ARN exists once the agent is deployed with the AgentCore CLI. |
| `runtimeSessionId` | A UUID per trip. The API needs at least 33 characters, and a UUID with hyphens has 36. |
| `payload` | JSON: `{"prompt": "<message>", "actor_id": "<traveler_id>", "session_id": "<runtimeSessionId>"}`. To be confirmed against the agent's entrypoint. |
| Response | Handle both `text/event-stream` (show text as it arrives) and `application/json` (show it when complete) |

`actor_id` is the traveller ID, so AgentCore Memory keeps preferences per traveller.

### Profile card data

The profile card reads the selected traveller with a DynamoDB `GetItem` on `workshop-trippilot-travelers` (table name from `/app/workshop/trippilot/travelers-table`). The UI only reads the selected traveller, which follows the privacy rule in the corporate travel policy. In mock mode it uses the four profiles in [data-and-policies.md](data-and-policies.md#travellers).

### Configuration

| Variable | Meaning | Default |
| - | - | - |
| `TRIPPILOT_BACKEND` | `mock` or `agentcore` | `mock` |
| `TRIPPILOT_AGENT_RUNTIME_ARN` | Agent runtime ARN | none, required for `agentcore` |
| `AWS_REGION` | Region | `us-west-2` |
| `AWS_CA_BUNDLE` | CA bundle for the Zscaler proxy, see [aws-environment.md](aws-environment.md#2-tls-interception-by-zscaler) | unset |

Credentials come from the shell environment. Nothing secret goes in the code or the repository.

### Done when

- In mock mode, the TRV-01 scenario runs through all six steps and ends with AT 215 economy plus Thameside Garden Hotel for 3 nights, USD 1,562.60, "Full refund before departure" and "Free hotel cancellation until 12 March".
- In AgentCore mode, the same conversation reaches the deployed agent and the replies appear in the chat.
- The confirmation button only appears while an itinerary is HELD.
- Switching traveller or pressing "New trip" starts a new `runtimeSessionId`.
- The app starts with one command, documented in the README.

## After the MVP

- Cancel a confirmed booking and show the exact refund amount and currency (scope step "If plans change").
- Out-of-policy flow: flag the option, show a within-policy alternative, and hold while waiting for manager approval.
- Flight and hotel options as cards with a "Choose" button, which needs structured output from the agent.
- Show which tools the agent called during a turn, for the demo.
- Disruption scenarios: airline cancellation, or a schedule change of more than 2 hours.

## Gaps between the MVP and the data

These came up while mapping the MVP to the tables and policies. Each needs a decision before or during the build.

| Item in the MVP | What the data has | Proposed handling |
| - | - | - |
| "To and from location" in the profile | The profile has `home_airport` only | Origin defaults to `home_airport`. The destination comes from the traveller's message. |
| "Budget (flight, hotel)" in the profile | Only `hotel_cap_per_night`. There is no flight budget. Flights are limited by `cabin_policy`. | Show the cabin policy instead of a flight budget, unless the team adds a flight budget field |
| "Cancellation policies" in the profile | Not in the profile. They come from the fare and hotel fields and the Knowledge Base. | Covered in step 5, not in the profile card |
| Searching flights by date | Flights have operating weekdays (`days`), not dates. 1 = Monday is assumed but not confirmed. | The agent maps the date to a weekday. The UI shows the date the traveller asked for. |
| Itinerary panel contents | The bookings table is empty, and the hold and confirm output format isn't defined | Agree a format with the Agent Architect (see below) |

## Open questions

- **Agent payload and response format:** does the agent accept `prompt`, `actor_id` and `session_id` as above? Does it stream?
- **Itinerary data:** should the panel read the booking from the bookings table by ID, or should the agent return the itinerary as structured data (for example a JSON block after the text)? Either way, the UI needs the booking ID from the agent.
- **Tool names:** the hotel search and booking confirmation tools haven't been named yet.
- **Framework:** Streamlit, as in the architecture diagram. Change this if the team prefers something else.
