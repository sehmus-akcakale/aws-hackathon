# TripPilot web UI spec

The web UI is the client box in `trippilot-architecture.drawio`: a Streamlit app on a laptop that talks to `TripPilotAgent` through `InvokeAgentRuntime`. The traveller plans a trip in a chat. The agent does the searching, the policy checks and the bookings. The UI shows the conversation, the traveller's profile and the current itinerary, and makes the confirmation step clear.

The flow and the data are described in [scope.md](scope.md) and [data-and-policies.md](data-and-policies.md). Account and connection details are in [aws-environment.md](aws-environment.md). The agent is in `AgentCoreProject/app/TripPilotAgent/main.py` and its tools are in `AgentCoreProject/lambda_functions/trippilot/handler.py`.

## MVP

The MVP covers one trip from the request to the final confirmation. The traveller fills in the trip form or types in the chat. The agent may answer several steps in one reply, for example the profile, flights and hotels together.

| # | Step | The traveller | The agent (tools) | The UI shows |
| - | - | - | - | - |
| 1 | Read traveller profile | Picks a traveller and fills in the trip form: from, to, date, nights, flight budget, hotel budget per night, hotel area, free cancellation, refundable flight | `get_traveler_profile` | Profile card: home airport, preferred currency, cabin policy, company hotel cap per night, seat and loyalty |
| 2 | Search flights | Sends the trip request | `search_flights`, `convert_currency` | Flight options with flight number, times, stops, fare in the original and the preferred currency (labelled "indicative"), refundable or not, change fee, baggage, within the cabin policy or not, within the flight budget or not |
| 3 | Find hotels | Same request | `search_hotels`, `convert_currency` | Hotel options with name, area, stars, nightly rate in both currencies, stay total, within the company cap and the hotel budget or not, and the free cancellation deadline as a date or "Non-refundable" |
| 4 | Confirm flight and hotel | Picks one flight and one hotel and asks to hold them | `hold_booking` | Itinerary panel: booking ID, flight, dates, cabin, hotel, nights, total in the preferred currency, policy flags, status HELD and the hold expiry time |
| 5 | Explain cancellation policy | Asks what happens if plans change, or the agent explains it with the hold | `search_travel_policies` | The flight refund rule and change fee in plain words, and the hotel free cancellation deadline, e.g. "Full refund before departure. Free hotel cancellation until 12 March." |
| 6 | Final confirmation | Clicks or types "Yes, please confirm this booking" | `confirm_booking`, `get_booking` | The agent restates flight, dates, cabin, hotel, total, refundability and cancellation deadline before confirming. After confirmation the itinerary panel shows status CONFIRMED |

### Budgets

The flight budget and the hotel budget come from the traveller, through the trip form or the chat. They are separate from the company policy in the profile:

| Limit | Source | When an option is above it |
| - | - | - |
| Flight budget (total, preferred currency) | Traveller | "Over budget". The traveller can still pick it. |
| Hotel budget per night (preferred currency) | Traveller | "Over budget". The traveller can still pick it. |
| Cabin policy | Profile `cabin_policy` | "Outside policy, needs manager approval" |
| Hotel cap per night | Profile `hotel_cap_per_night` | "Outside policy, needs manager approval" |

Both budgets are optional. The UI sends them to the agent as text in the trip request. The `search_hotels` tool can filter on a nightly rate (`max_nightly_rate`). No tool takes a flight budget, so the agent compares flight totals itself.

### Screen layout

- **Sidebar**
  - Traveller picker: TRV-01 to TRV-04. This is a demo selector, not authentication. Changing the traveller starts a new trip.
  - Profile card for the selected traveller (step 1).
  - Trip form with a "Plan trip" button. "From" defaults to the home airport. The button sends the trip request into the chat as a normal message.
  - "New trip" button that clears the chat and the itinerary and starts a new session.
  - Backend indicator: "Mock" or "AgentCore".
- **Main area, left:** the chat. Agent replies render as Markdown, so the agent can return options as tables.
- **Main area, right:** the itinerary panel. It is empty until a booking is held.
- **Confirmation button:** shown in the itinerary panel only while the booking is HELD. It sends "Yes, please confirm this booking" into the chat. The UI never confirms a booking itself; the agent decides from the message, as the corporate travel policy requires. If the booking has policy flags, the panel shows them above the button.

### Backends

The UI has two backends, chosen with `TRIPPILOT_BACKEND`.

- **Mock:** answers from the seed data in `future-vision-setup/trippilot-extracted/`, with the same rates and rules as the Lambda tools. Bookings live in memory for the browser session. It needs no AWS access, so the UI and the demo can be built before the agent is deployed. It understands the trip request from the form, a request to hold, a question about cancellation and an explicit confirmation.
- **AgentCore:** calls `InvokeAgentRuntime` with boto3 and reads the profile and bookings from DynamoDB.

### Calling the agent

| Item | Value |
| - | - |
| API | `InvokeAgentRuntime` on the `bedrock-agentcore` client, SigV4 with the caller's AWS credentials |
| `agentRuntimeArn` | `TRIPPILOT_AGENT_RUNTIME_ARN`. The runtime must be in the account of the credentials. |
| `runtimeSessionId` | A UUID per trip (36 characters; the API needs at least 33) |
| `payload` | `{"prompt": "<message>", "actor_id": "<traveler_id>", "session_id": "<runtimeSessionId>"}`, which is what `main.py` reads |
| Prompt | The UI starts every prompt with `Traveller ID: TRV-01.`. The agent uses `actor_id` for memory only, so the model wouldn't know the traveller otherwise. The chat shows the message without this line. |
| Response | The entrypoint returns one string, so the body is a JSON string. The UI also accepts `text/event-stream` and Strands message objects, in case the agent starts streaming. |
| Timeouts and retries | Read timeout 300 seconds. No automatic retries, because a retried request could hold a second booking. |

### Profile and itinerary data

The UI reads data directly with DynamoDB `GetItem`. It never scans and never writes. Table names come from Parameter Store under `/app/workshop/trippilot`.

- **Profile card:** the selected traveller from the travelers table. Only the selected traveller is read, following the privacy rule in the corporate travel policy.
- **Itinerary panel:** after each agent reply, the UI looks for a booking ID (`BK-` followed by 8 hex characters, the format `hold_booking` creates). It reads the latest one from the bookings table, and the flight and hotel from their tables for names and times. A "Refresh" button reads it again.

The AWS credentials running the UI need `bedrock-agentcore:InvokeAgentRuntime`, `ssm:GetParameter` on `/app/workshop/trippilot/*`, and `dynamodb:GetItem` on the four tables.

### Configuration

| Variable | Meaning | Default |
| - | - | - |
| `TRIPPILOT_BACKEND` | `mock` or `agentcore` | `mock` |
| `TRIPPILOT_AGENT_RUNTIME_ARN` | Agent runtime ARN | none, required for `agentcore` |
| `AWS_REGION` | Region | `us-west-2` |
| `AWS_CA_BUNDLE` | CA bundle for the Zscaler proxy, see [aws-environment.md](aws-environment.md#2-tls-interception-by-zscaler) | unset |

Credentials come from the shell environment. Nothing secret goes in the code or the repository.

### Done when

- In mock mode, TRV-01 asking for DXB → LHR on 2027-03-14, 3 nights, City centre, free cancellation and a refundable flight gets AT 215 economy plus Thameside Garden Hotel held for USD 1,562.60, with "Free cancellation until 12 March". The booking is confirmed only after "Yes, please confirm this booking".
- In AgentCore mode, the same conversation reaches the deployed agent, the replies appear in the chat, and a booking the agent holds appears in the itinerary panel.
- The confirmation button only appears while the booking is HELD.
- Switching traveller or pressing "New trip" starts a new `runtimeSessionId`.
- The app starts with one command, documented in `ui/README.md`.

## After the MVP

- Cancel a booking and show the exact refund amount and currency (scope step "If plans change"). `cancel_booking` already returns the refunds.
- Out-of-policy flow: flag the option, show a within-policy alternative, and hold while waiting for manager approval.
- Flight and hotel options as cards with a "Choose" button, which needs structured output from the agent.
- Show which tools the agent called during a turn, for the demo.
- Stream replies, once the agent streams.
- Disruption scenarios: airline cancellation, or a schedule change of more than 2 hours.

## To fix once the agent is deployed

- **Runtime ARN and account:** the agent hasn't been deployed yet. `AgentCoreProject` uses account `779252723544`, while [aws-environment.md](aws-environment.md) lists `739233121267`. The UI needs the ARN, and credentials for the account where it runs.
- **Traveller ID in the agent:** passing `actor_id` into the system prompt in `main.py` would let us drop the `Traveller ID` line from the prompt.
- **Booking ID in replies:** the itinerary panel only works if the agent mentions the booking ID after a hold. The system prompt doesn't ask for it yet.
- **Budgets:** check that the agent uses the flight and hotel budgets from the trip request.
- **Response format:** check the real response body against the parser, and switch to streaming if the agent streams.
