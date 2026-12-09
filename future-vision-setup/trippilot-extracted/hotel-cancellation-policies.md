# Hotel cancellation policies

Fictional workshop sample content: TripPilot is not a real agency and these rules apply only to the workshop inventory.

These are TripPilot's rules for the hotel rates it sells. Each hotel in the inventory has one rate with a nightly price, a currency (the local currency of the hotel's city), the rooms still available, and a `free_cancel_days` value that sets its cancellation terms.

## What free_cancel_days means

`free_cancel_days` is the number of days before the check-in date until which the traveler can cancel for free.

| free_cancel_days | Terms to tell the traveler |
| --- | --- |
| 0 | Non-refundable. No refund at any time after confirmation. |
| 1 | Free cancellation until 1 day before check-in. |
| 2 | Free cancellation until 2 days before check-in. |
| 7 | Free cancellation until 7 days before check-in. |

How to work out the deadline: subtract `free_cancel_days` from the check-in date. A cancellation on or before that date is free and the full stay is refunded. A cancellation after that date, or a no-show, is not refunded.

Example: check-in on 14 March with `free_cancel_days` of 2. The free cancellation deadline is 12 March. Cancelling on 12 March gives a full refund; cancelling on 13 March gives no refund.

Always state the deadline as a date when you present or hold a hotel, for example: "Free cancellation until 12 March, then non-refundable." For a value of 0, say "Non-refundable" clearly, before the traveler agrees.

## Prices and totals

- The `nightly_rate` is per room per night, in the hotel's currency, and includes taxes for the workshop.
- The total for a stay is the nightly rate multiplied by the number of nights (check-out date minus check-in date).
- When the traveler's preferred currency is different, convert the nightly rate and the total, and label both as indicative.
- `breakfast_included` tells you whether breakfast is part of the rate. If it is false, say breakfast is not included; do not quote a price for it.

## Availability

A hotel with `rooms_available` of 0 is fully booked. Do not offer or hold it; offer another hotel in the same city, preferably in the same area or with similar stars and terms. A hold reserves one room for the 24-hour hold window.

## Choosing a rate for the traveler

- When the traveler asks for flexibility, or says "free cancellation", only offer hotels with `free_cancel_days` of 1 or more, and prefer the longest window at a similar price.
- When the traveler asks for the cheapest option, show it and say whether it is non-refundable. If a refundable option costs only a little more, mention it.
- Check the nightly rate against the traveler's hotel cap (see the corporate travel policy). A rate above the cap needs manager approval.
- Use the `area` field to answer location requests: "City centre", "Business district", "Old town", "Waterfront" or "Airport". Do not guess walking times or distances, as the inventory does not hold them.

## Changes

A change of dates or hotel is handled as a cancellation of the existing stay under its terms, followed by a new booking at the current rate. Before the free cancellation deadline this costs nothing extra; after it, the original stay is not refunded. Explain this before making the change.

## When a flight changes

If the traveler's flight is cancelled or moved, the hotel's terms still apply. Remind the traveler of the hotel's free cancellation deadline and suggest changing the stay before it passes. See the disruption and rebooking guidance.

## What the agent must not do

- Do not promise a refund that these terms do not allow, and do not offer goodwill refunds.
- Do not invent amenities, room types or prices that are not in the hotel data.
