# TripPilot MVP plan: disruption-aware corporate travel

This extends the workshop starter kit into one complete journey:

Natural-language request → flight and hotel search → itinerary optimisation → hold → verified approval → confirmation → simulated flight cancellation → recovery plan → approved replacement.

It reuses the existing Strands agent, AgentCore Runtime, MCP Gateway, Lambda handler, DynamoDB tables, Knowledge Base, Memory and Parameter Store. It adds no new infrastructure.

## What we found in the starter kit

| Area | Finding | What we do |
| - | - | - |
| Flight arrival | All 45 flights have `arrive_time` and `arrive_day_offset` (7 arrive the next day). Times are local with no time zone. Flights are weekday templates, not dated. | Arrival date = flight date + offset. Hotel checks work to the day, not the hour. |
| Inventory | Holds and confirmations don't reduce `seats` or `rooms_available`. Sold out in the seed data: AT 215 business, `FL-DXB-CDG-2` economy, `HT-DXB-3`, `HT-PAR-1`. | Check availability at hold time and don't reduce it, so the demo data stays stable. |
| Partial cancellation | `cancel_booking` cancels the whole booking. There is no per-item status. | A rebooking replaces the flight item in the booking and records the change in `history`. Nothing is partially cancelled. |
| Lambda role (`workshop-lambda-role`) | DynamoDB `GetItem`, `PutItem`, `UpdateItem`, `Query`, `Scan` and batch calls on `workshop-*`. No `TransactWriteItems`, no `DeleteItem`, no new tables. | Approvals and disruption events are extra items in the bookings table (`APPROVAL#…`, `DISRUPTION#…`). Updates are conditional, one item at a time. |
| Agent runtime policy | No DynamoDB and no Lambda invoke | The agent only reaches data through Gateway tools, so it can't create an approval. To verify on the deployed role. |
| `setup.sh` | Rewrites `handler.py`, the tool schemas, `main.py` and `pyproject.toml` on every run | Redeploy with `aws lambda update-function-code` and `agentcore deploy`, not `setup.sh` |
| Agent response | `main.py` returns plain text only | Return JSON with the text, the tool calls and the structured tool results |
| AWS access | Not verified: no credentials on this laptop. The agent config uses account `779252723544`; docs/aws-environment.md lists `739233121267`. | On hold. Everything is built and tested locally first. |

## Decisions

| Question | Decision |
| - | - |
| Languages | English and Arabic, with a button to switch. Arabic uses a right-to-left layout. With Arabic selected, the agent is asked to reply in Arabic. |
| Fare terms after an airline cancellation | TripPilot is a booking tool, not the airline or an agency. The replacement flight's terms are shown as the inventory lists them, with a note that the airline sets the final terms. The amount paid stays the same: no change fee and no fare difference in the same cabin, as in `disruption-and-rebooking.md`. |
| When the simulated cancellation happens | Chosen in the recovery view: "on the day" (default; same-day flights have left, so the traveller arrives a day late and loses the first hotel night) or "two days before" (same-day flights still available, so the hotel is kept). |
| Late arrival at the hotel | We assume the hotel is told about the late arrival, so it keeps the remaining nights. The missed nights are lost after the free cancellation deadline. |
| Expected cost | Fixed, labelled scenario probabilities: 85% the trip goes ahead, 10% the traveller cancels before the hotel deadline, 5% after it |
| Trip questions | Keep the chat's questions, and add a total trip budget |

## Changes

### 1. Backend modules (`AgentCoreProject/lambda_functions/trippilot/trippilot_core/`)

Plain Python with no AWS calls, so the Lambda and the UI's mock mode run the same code.

| Module | Does |
| - | - |
| `pricing.py` | Indicative rates, conversion, totals, with the same rounding as the handler |
| `policy.py` | Cabin policy, hotel cap, and flight, hotel and total trip budgets |
| `refunds.py` | Refunds per item and scenario (traveller cancels, airline cancels, no-show) on a date |
| `exposure.py` | Refundable amount, cancellation exposure and expected cost |
| `optimizer.py` | Flight and hotel pairs, then cheapest, balanced and flexible options |
| `disruption.py` | Synthetic cancellation events and replacement options with the cost comparison |
| `approvals.py` | Approval records tied to booking, operation and quote; single use; 10-minute expiry |
| `bookings.py` | Hold, confirm, cancel and rebook with approval checks and conditional updates |
| `store.py` | The storage interface, with an in-memory version for tests and mock mode |

### 2. Handler and tool schemas

- New Gateway tools: `optimize_itinerary`, `preview_refund`, `get_disruption_event`, `execute_rebooking`.
- `confirm_booking`, `cancel_booking` and `execute_rebooking` need a valid approval for that operation and quote.
- App actions `approve` and `simulate_disruption` only run on a direct Lambda invoke, never through the Gateway (Gateway calls carry `bedrockAgentCoreToolName`). This needs `lambda:InvokeFunction` for the UI's credentials; the fallback is the UI writing the approval item directly.
- There is no end-user login: "trusted" means a button press in the UI under the participant's IAM credentials.

### 3. Agent (`main.py`)

New system prompt rules, `actor_id` in the prompt, and a JSON response with tool calls and results.

### 4. Frontend (`ui/`)

Navy `#142C46`, teal `#0D9488`, light grey `#F3F5F9`, amber `#D97706` for warnings. English and Arabic. Three views: travel workspace, comparison, disruption recovery. Agent activity from the actual tool calls. Mock mode runs the backend modules.

### 5. Tests

Normal booking, insufficient inventory, policy violations, budget violations, refund amounts, unauthorised confirmation, expired approval, duplicate confirmation and disruption recovery.

## Order of work

1. Backend modules and tests (local)
2. Handler, schemas, app actions
3. `main.py`
4. UI views in mock mode
5. Deploy (after the access check)
6. End-to-end demo on AWS
