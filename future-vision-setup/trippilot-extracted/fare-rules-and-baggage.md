# Fare rules and baggage

Fictional workshop sample content: TripPilot is not a real agency and these rules apply only to the workshop inventory.

These are TripPilot's rules for the flight fares it sells. Every flight in the inventory lists, per cabin, a fare, the seats left, whether the fare is refundable, and a change fee. The fare and change fee are in the flight's `currency`, which is the currency of the departure market. When quoting a traveler, convert to their preferred currency and label the result as indicative.

## Fare types

| Fare type | Refund on traveler cancellation | Change before departure | Typical use |
| --- | --- | --- | --- |
| Refundable | Full fare refunded if cancelled before departure | Free (change fee 0) plus any fare difference | Plans that may move, corporate trips with open dates |
| Non-refundable | No refund of the fare | Allowed for the listed change fee plus any fare difference | Fixed plans where the lowest price matters most |

- The `refundable` flag on the cabin is the source of truth. Do not assume a business fare is refundable; check the flag.
- A non-refundable fare can still be changed. The traveler pays the change fee shown on that cabin and any difference between the old and new fare. If the new fare is lower, the difference is not refunded.
- Cancellation after departure, or failing to board (no-show), forfeits the fare on every fare type.
- Changes are only to the same origin and destination. A different route is a new booking, and the old one is cancelled under its own fare rules.

## How to compare options

When a traveler asks for the cheapest option, compare the fare for the requested cabin. When they ask for flexibility, or say their dates might move, show the cheapest refundable fare as well, and state the price difference between it and the cheapest non-refundable fare. Always state the refundability and change fee of the option you recommend, in plain words, for example: "Non-refundable. Changes cost AED 300 plus any fare difference."

## Seats and sold-out cabins

A cabin with `seats` of 0 is sold out on that flight. Do not offer or hold it. Offer the other cabin if the traveler's travel policy allows it, or another flight on the same route. Seat counts are per cabin and per flight template, and a hold reserves a seat for its 24-hour hold window.

## Stops

`stops` of 0 means a non-stop flight. `stops` of 1 means one connection, and the duration includes the connection time. Always mention the connection when you present the option.

## Checked baggage

Each flight lists the checked baggage allowance per cabin in `baggage_kg`. That figure is the total weight allowed per passenger, and it is what the agent should quote.

| Cabin | Checked allowance in the inventory | Cabin bag |
| --- | --- | --- |
| Economy | 20 to 30 kg depending on the flight | One bag up to 7 kg plus one small personal item |
| Business | 32 to 40 kg depending on the flight | Two bags up to 7 kg each plus one small personal item |

- Short regional economy-only flights may have a lower allowance (20 or 23 kg). Quote the figure on the flight, not a general number.
- A single checked bag may not weigh more than 32 kg, whatever the total allowance.
- Excess baggage is paid to the airline at the airport. TripPilot does not sell extra baggage and the agent must not quote a price for it.
- On a connecting itinerary, the allowance of the first flight applies to the whole journey.

## Currency of fares

Fares are stored in the departure market's currency (for example AED from Dubai, GBP from London, SGD from Singapore). The amount charged at booking is the stored fare. Converted amounts are indicative, can differ from the card statement, and must be labelled "indicative" when shown.

## What the agent must not do

- Do not promise a refund or a free change that the fare rules above do not allow.
- Do not invent a fare, fee or baggage figure. If a value is missing from the flight data, say it is not available and suggest the traveler check with the airline.
- Do not quote real airline rules. These rules apply to TripPilot's fictional inventory only.
