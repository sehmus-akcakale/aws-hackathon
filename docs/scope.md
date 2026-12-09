# TripPilot scope

## Problem statement

> "I need to be in London for a Monday meeting. Find me a flight from Dubai and a hotel near the city centre, within my company's travel policy."

## What we build

An AI travel-planning agent that:

- Searches flights and hotels globally
- Applies the traveller's corporate travel policy
- Supports preferred currencies
- Explains fare conditions and cancellation rules
- Holds the best itinerary options
- Books only after traveller approval

## Example agent flow

1. **Read traveller profile**
   - Home airport: DXB
   - Preferred currency: USD
   - Flight policy: Economy
   - Hotel budget cap: USD 250/night
2. **Search flights**
   - Find Dubai → London flights for Sunday
   - Compare price, number of stops and refundability
3. **Find hotels**
   - Search central London hotels for 3 nights
   - Filter by policy-compliant budget
   - Display free cancellation dates
4. **Recommend and hold the best option**
   - Refundable direct flight
   - 4-star central London hotel
   - Total cost: USD 1,562.60
   - Fully within policy
5. **Explain policy rules**
   - Flight refund conditions
   - Hotel cancellation policy
   - Example: full flight refund before departure and free hotel cancellation until 12 March
6. **Confirm before booking**
   - Booking proceeds only after user approval ("Yes, book it")
   - If plans change: cancel reservations and display the exact refund amount

[data-and-policies.md](data-and-policies.md#worked-example-the-scope-scenario-against-the-real-data) maps this flow to the actual workshop data.

## Suggested team roles (3-5 people)

| Role | Responsibility |
| - | - |
| Agent Architect | System prompt, orchestration, multi-step reasoning |
| Data & Knowledge Lead | Knowledge base, policy data, retrieval setup |
| API & Integration Developer | AWS Lambda functions, APIs, AgentCore tool integration |
| Front-End & Demo Owner | UI, demo video, presentation deck |
| Tester & Submission Lead | Testing, README, GitHub repository, final submission |

## Value proposition

A policy-aware travel assistant that handles discovery, compliance, booking and cancellations while keeping travellers informed and in control.
