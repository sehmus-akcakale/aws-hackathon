# TripPilot web UI spec

The web UI is the client box in `trippilot-architecture.drawio`: a Streamlit app on a laptop that talks to `TripPilotAgent` through `InvokeAgentRuntime`. The traveller plans a trip in a chat. The agent does the searching, the policy checks and the bookings. The UI shows the conversation, the trip profile the traveller has given so far, and the current itinerary, and makes the confirmation step clear.

The flow and the data are described in [scope.md](scope.md) and [data-and-policies.md](data-and-policies.md). Account and connection details are in [aws-environment.md](aws-environment.md). The agent is in `AgentCoreProject/app/TripPilotAgent/main.py` and its tools are in `AgentCoreProject/lambda_functions/trippilot/handler.py`.

## MVP

The MVP covers one trip from the first question to the final confirmation. The chat opens by asking for everything it needs (see [Trip questions](#trip-questions)) and keeps asking until nothing is missing. Each answer appears in the sidebar straight away. Then the UI sends the whole trip to the agent in one request. The agent may answer several steps in one reply, for example flights and hotels together.

| # | Step | The traveller | The agent (tools) | The UI shows |
| - | - | - | - | - |
| 1 | Read traveller profile | Answers the chat's questions: traveller ID, from, to, date, nights, cabin, flight budget, hotel budget per night, hotel area, refundable flight, free hotel cancellation | None. The UI asks the questions and reads the company policy for the traveller ID. | Trip profile card with each answer, or "not answered yet". Company policy card: home airport, preferred currency, cabin policy, company hotel cap per night, seat and loyalty |
| 2 | Search flights | Nothing; the UI sends the trip request when the last answer is in | `get_traveler_profile`, `search_flights`, `convert_currency` | Flight options with flight number, times, stops, fare in the original and the preferred currency (labelled "indicative"), refundable or not, change fee, baggage, within the cabin policy or not, within the flight budget or not |
| 3 | Find hotels | Same request | `search_hotels`, `convert_currency` | Hotel options with name, area, stars, nightly rate in both currencies, stay total, within the company cap and the hotel budget or not, and the free cancellation deadline as a date or "Non-refundable" |
| 4 | Confirm flight and hotel | Picks one flight and one hotel and asks to hold them | `hold_booking` | Itinerary panel: booking ID, flight, dates, cabin, hotel, nights, total in the preferred currency, policy flags, status HELD and the hold expiry time |
| 5 | Explain cancellation policy | Asks what happens if plans change, or the agent explains it with the hold | `search_travel_policies` | The flight refund rule and change fee in plain words, and the hotel free cancellation deadline, e.g. "Full refund before departure. Free hotel cancellation until 12 March." |
| 6 | Final confirmation | Clicks or types "Yes, please confirm this booking" | `confirm_booking`, `get_booking` | The agent restates flight, dates, cabin, hotel, total, refundability and cancellation deadline before confirming. After confirmation the itinerary panel shows status CONFIRMED |

### Trip questions

The chat starts with a greeting that lists every question, with an example answer. The traveller can answer everything in one message or one thing at a time. After each message the UI:

1. Reads every answer it can find in the message, such as "TRV-01", "Dubai to London", "14 March", "3 nights", "economy", "hotel budget 250 a night", "city centre", "refundable flight" or "no free cancellation". A later answer replaces an earlier one.
2. Accepts a short reply for the question it asked last, such as "3", "yes", "no budget", "LHR" or "home" (the home airport).
3. Checks the answers. The traveller ID must exist, the date can't be in the past, and the stay must be 1 to 30 nights. If an answer fails, the chat says why and asks again.
4. Says what it recorded, updates the sidebar, and asks the next missing question. If it found nothing, it says so and asks again.

| # | Question | Accepted answers |
| - | - | - |
| 1 | Traveller ID | `TRV-01`, `trv1`, or `1` when asked |
| 2 | Flying from | An airport code, or a city in the workshop data (Dubai, London, Paris, ...). "Home" gives the home airport. |
| 3 | Flying to | Same as above |
| 4 | Departure date | `2027-03-14`, `14/03/2027`, `14 March`, `March 14`. Without a year it's the next 14 March. |
| 5 | Nights | A number from 1 to 30 |
| 6 | Cabin | Economy or business. "Business trip" doesn't count. |
| 7 | Flight budget, total | A number in the preferred currency, or "no budget" |
| 8 | Hotel budget per night | A number in the preferred currency, or "no budget" |
| 9 | Hotel area | City centre, business district, old town, waterfront, airport, or anywhere |
| 10 | Refundable flight | Yes or no |
| 11 | Free hotel cancellation | Yes or no |

The traveller ID comes first because the tools need it: `hold_booking` checks the company policy against the stored record. It also sets the currency of the budgets. It's a typed ID, not authentication.

The questions are answered by rules in the UI (`ui/trippilot_ui/intake.py`), not by a model. The answers stay predictable and the sidebar always matches the chat. Once the trip request has been sent, every later message goes to the agent. Changes after that point, such as "make it 4 nights", are handled by the agent but don't update the sidebar.

### Budgets

The flight budget and the hotel budget come from the traveller, through the trip questions. They are separate from the company policy in the profile:

| Limit | Source | When an option is above it |
| - | - | - |
| Flight budget (total, preferred currency) | Traveller | "Over budget". The traveller can still pick it. |
| Hotel budget per night (preferred currency) | Traveller | "Over budget". The traveller can still pick it. |
| Cabin policy | Profile `cabin_policy` | "Outside policy, needs manager approval" |
| Hotel cap per night | Profile `hotel_cap_per_night` | "Outside policy, needs manager approval" |

Both budgets are optional. The UI sends them to the agent as text in the trip request. The `search_hotels` tool can filter on a nightly rate (`max_nightly_rate`). No tool takes a flight budget, so the agent compares flight totals itself.

### Screen layout

- **Sidebar**
  - Backend indicator: "Mock" or "AgentCore".
  - Trip profile card: each question with its answer, "asking now", or "not answered yet", and a progress bar.
  - Company policy card, once the traveller ID is known (step 1).
  - "New trip" button that clears the answers, the chat and the itinerary and starts a new session.
- **Main area, left:** the chat, starting with the greeting. Agent replies render as Markdown, so the agent can return options as tables. The reply to the trip request has a collapsed "Trip request sent to the agent" section showing the exact text sent.
- **Main area, right:** the itinerary panel. It is empty until a booking is held.
- **Confirmation button:** shown in the itinerary panel only while the booking is HELD. It sends "Yes, please confirm this booking" into the chat. The UI never confirms a booking itself; the agent decides from the message, as the corporate travel policy requires. If the booking has policy flags, the panel shows them above the button.

### Backends

The UI has two backends, chosen with `TRIPPILOT_BACKEND`.

- **Mock:** answers from the seed data in `future-vision-setup/trippilot-extracted/`, with the same rates and rules as the Lambda tools. Bookings live in memory for the browser session. It needs no AWS access, so the UI and the demo can be built before the agent is deployed. It understands the trip request, a request to hold, a question about cancellation and an explicit confirmation.
- **AgentCore:** calls `InvokeAgentRuntime` with boto3 and reads the profile and bookings from DynamoDB.

### Calling the agent

| Item | Value |
| - | - |
| API | `InvokeAgentRuntime` on the `bedrock-agentcore` client, SigV4 with the caller's AWS credentials |
| `agentRuntimeArn` | `TRIPPILOT_AGENT_RUNTIME_ARN`. The runtime must be in the account of the credentials. |
| `runtimeSessionId` | A UUID per trip (36 characters; the API needs at least 33) |
| `payload` | `{"prompt": "<message>", "actor_id": "<traveler_id>", "session_id": "<runtimeSessionId>"}`, which is what `main.py` reads |
| Prompt | The first prompt is the trip request built from the answers, for example "Find me an economy flight from DXB to LHR on 2027-03-14 and a hotel in LON (City centre) for 3 nights, ... My hotel budget is USD 250 per night. I want a refundable flight. I want free hotel cancellation. Show prices in USD." The UI starts every prompt with `Traveller ID: TRV-01.`. The agent uses `actor_id` for memory only, so the model wouldn't know the traveller otherwise. The chat shows the message without this line. |
| Response | The entrypoint returns one string, so the body is a JSON string. The UI also accepts `text/event-stream` and Strands message objects, in case the agent starts streaming. |
| Timeouts and retries | Read timeout 300 seconds. No automatic retries, because a retried request could hold a second booking. |

### Profile and itinerary data

The UI reads data directly with DynamoDB `GetItem`. It never scans and never writes. Table names come from Parameter Store under `/app/workshop/trippilot`.

- **Company policy card:** the traveller from the travelers table, once the traveller gives their ID. The UI reads only that traveller, following the privacy rule in the corporate travel policy.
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

- The chat opens with the greeting and keeps asking until all 11 answers are in, whether they come in one message or one at a time. Each answer shows in the sidebar.
- In mock mode, TRV-01 answering DXB → LHR on 14 March 2027, 3 nights, economy, City centre, refundable flight and free cancellation gets AT 215 economy plus Thameside Garden Hotel held for USD 1,562.60, with "Free cancellation until 12 March". The booking is confirmed only after "Yes, please confirm this booking".
- In AgentCore mode, the same conversation reaches the deployed agent, the replies appear in the chat, and a booking the agent holds appears in the itinerary panel.
- The confirmation button only appears while the booking is HELD.
- "New trip" clears the answers and starts a new `runtimeSessionId`.
- The app starts with one command, documented in `ui/README.md`.

## After the MVP

- Edit an answer from the sidebar, and keep the sidebar in step when the traveller changes the trip after the request has gone to the agent.
- Let a model read the answers, for phrasings the rules miss, for example through a structured-output call to the agent.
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
- **Trip request:** check that the agent uses everything in the trip request, especially the flight and hotel budgets, the cabin and the refundable flight preference.
- **Response format:** check the real response body against the parser, and switch to streaming if the agent streams.
