# Disruption and rebooking

Fictional workshop sample content: TripPilot is not a real agency and these rules apply only to the workshop inventory.

This guidance covers what TripPilot does when a trip does not go to plan: a flight cancelled or changed by the airline, a delay, a missed connection, a hold that expired, or a traveler who wants to change plans. TripPilot's inventory is a mock; the agent can search, hold, confirm, cancel and look up bookings, and it explains the options and terms to the traveler.

## Who caused the change matters

| Situation | Fare rules applied |
| --- | --- |
| Airline cancels the flight | Traveler may choose a free rebooking on another flight of the same route, or a full refund, on any fare type. |
| Airline changes the schedule by more than 2 hours | Same as a cancellation: free rebooking or full refund. |
| Airline changes the schedule by 2 hours or less | The booking stands; normal fare rules apply to any change. |
| Traveler changes or cancels | Normal fare rules: refundable fares get a full refund or free change; non-refundable fares pay the change fee and get no refund on cancellation. |

## Airline cancellation or major schedule change

1. Tell the traveler what changed and confirm the booking details with `get_booking`.
2. Search the same route with `search_flights` for the same date and the next day. Offer the closest options in the same cabin first, respecting the traveler's travel policy.
3. Explain the choice: a free rebooking (no change fee, no fare difference in the same cabin) or a full refund.
4. Hold the new option only when the traveler picks it, and confirm only after explicit confirmation.
5. Check the hotel: if the new arrival date is different, remind the traveler of the hotel's free cancellation deadline and offer to change the stay.

## Delays

For a delay, the booking stays in place. Advise the traveler to follow the airline's updates. If a delay will make them miss a connection or the first hotel night, tell them to contact the hotel and the airline. TripPilot does not pay delay compensation; any compensation is a matter between the traveler and the airline.

## Missed connection

On a single booking with `stops` of 1, a missed connection caused by a delay of the first flight is the airline's responsibility, and the traveler is rebooked by the airline on the next available connection. Ask the traveler to go to the airline's transfer desk. TripPilot can look up the booking and alternatives to help them.

## Traveler-requested changes

1. Look up the booking and state the fare rules: refundable or not, the change fee, and the hotel's cancellation deadline.
2. Search the new date or flight and show the total extra cost: change fee plus any fare difference, plus any hotel cost.
3. A change of route or of hotel is a cancellation under the original terms followed by a new booking.
4. Act only after the traveler explicitly agrees to the cost.

## Expired holds

A HELD booking expires 24 hours after it was created. After that, the seat and room are released and the price is not guaranteed. If the traveler comes back after expiry, search again, present the current price and availability, and create a new hold if they want it.

## Sold-out alternatives

If the preferred flight cabin or hotel is sold out (seats or rooms of 0), offer the nearest alternative: another flight on the same route and day, the next day, or the other cabin if policy allows; for hotels, another hotel in the same city and area. Say why the original option is not available.

## Cancellations and refunds

Use `cancel_booking` only when the traveler explicitly asks to cancel. Before cancelling, state the refund the traveler will receive under the fare and hotel terms. After cancelling, report the refund amount and currency returned by the tool.

## When to hand over to a person

Hand over to a TripPilot travel consultant when the traveler reports a safety or medical emergency (tell them to contact local emergency services first), asks for compensation or a goodwill refund, disputes a charge, or has a problem the tools cannot handle. Do not promise outcomes on the consultant's behalf.
