# Workshop data and travel policies

All data is fictional workshop sample content. TripPilot is not a real agency.

## Inventory overview

- **Flights:** 45 flight templates. Most routes go through DXB or LHR. There are 4 DXB → LHR flights.
- **Hotels:** 44 hotels in 13 cities: AMS, AUH, DOH, DXB, FRA, IST, JED, LON, MAD, NYC, PAR, RUH, SIN.
- **Travellers:** 4 profiles.
- **Bookings:** empty. Holds and confirmations from the agent will be written here.

## Flights table fields

| Field | Example | Notes |
| - | - | - |
| `flight_id` | `FL-DXB-LHR-2` | Partition key |
| `flight_number` | `AT 215` | |
| `origin`, `destination` | `DXB`, `LHR` | Airport codes |
| `depart_time`, `arrive_time` | `14:20`, `17:55` | Local times |
| `arrive_day_offset` | `0` | `1` means it arrives the next day |
| `duration_min` | `455` | Used for the 6-hour business rule |
| `stops` | `0` | `0` is non-stop, `1` is one connection |
| `days` | `1234567` | Operating weekdays. We assume 1 = Monday and 7 = Sunday, which hasn't been confirmed. |
| `currency` | `AED` | Departure market's currency |
| `cabins.economy` / `cabins.business` | map | `fare`, `seats`, `refundable` (bool), `change_fee` |
| `baggage_kg.economy` / `baggage_kg.business` | `23` | Total checked allowance per passenger |

### DXB → LHR flights

All fares are in AED.

| Flight | Departs | Arrives | Duration | Stops | Days | Economy fare | Econ. refundable | Econ. change fee | Econ. seats | Business fare | Bus. refundable | Bus. seats | Bag kg (Y/J) |
| - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| GH 105 | 02:30 | 05:55 | 445 min | 0 | daily | 1980 | No | 450 | 40 | 10950 | Yes | 4 | 30 / 40 |
| GH 101 | 07:45 | 11:15 | 450 min | 0 | daily | 2350 | No | 300 | 24 | 11800 | Yes | 6 | 30 / 40 |
| LS 433 | 09:10 | 15:20 | 610 min | 1 | 2467 | 1720 | No | 400 | 18 | 8600 | No | 8 | 23 / 32 |
| AT 215 | 14:20 | 17:55 | 455 min | 0 | daily | 3150 | **Yes** | 0 | 12 | 13900 | Yes | **0 (sold out)** | 23 / 32 |

## Hotels table fields

`hotel_id` (partition key), `name`, `city`, `city_code`, `country`, `area` (City centre, Business district, Old town, Waterfront, Airport), `stars`, `nightly_rate`, `currency` (local), `free_cancel_days`, `breakfast_included`, `rooms_available`, `amenities` (list).

### London hotels (city_code LON)

All rates are in GBP per room per night.

| Hotel | Area | Stars | Nightly rate | Free cancel days | Breakfast | Rooms | Amenities |
| - | - | - | - | - | - | - | - |
| HT-LON-1 Thameside Garden Hotel | City centre | 4 | 185 | 2 | Yes | 6 | wifi, gym, restaurant |
| HT-LON-2 Fleet Lane Rooms | City centre | 3 | 129 | 0 (non-refundable) | No | 10 | wifi, 24h front desk |
| HT-LON-3 The Kingsway Grand | City centre | 5 | 395 | 7 | Yes | 3 | wifi, spa, gym, restaurant, concierge |
| HT-LON-4 Docklands Quay Business Hotel | Business district | 4 | 210 | 1 | No | 7 | wifi, gym, business centre |

## Travellers

| Traveller | Home airport | Preferred currency | Cabin policy | Hotel cap per night | Seat | Loyalty |
| - | - | - | - | - | - | - |
| TRV-01 Alex Sample | DXB | USD | economy | 250 USD | aisle | Gulf Horizon Air Horizon Miles (Silver) |
| TRV-02 Jordan Example | LHR | GBP | business_over_6h | 220 GBP | window | Atlas Airways Atlas Club (Gold) |
| TRV-03 Sam Placeholder | RUH | SAR | economy | 900 SAR | aisle | Lionstar Pride Rewards (Blue) |
| TRV-04 Riley Testcase | SIN | SGD | business_over_6h | 400 SGD | window | Meridian Pacific Voyager (Platinum) |

The corporate travel policy says the hotel cap is in the traveller's preferred currency.

## Policy rules from the Knowledge Base

These are summaries. The source documents are in the Knowledge Base bucket listed in [aws-environment.md](aws-environment.md#bedrock-knowledge-base).

### Flight fares (`fare-rules-and-baggage.md`)

- **Refundable fare:** full refund if the traveller cancels before departure. Changes are free (change fee 0), plus any fare difference.
- **Non-refundable fare:** no refund of the fare if the traveller cancels. Changes are allowed for the listed change fee plus any fare difference. If the new fare is lower, the difference is not refunded.
- Cancelling after departure, or not boarding (a no-show), forfeits the fare on every fare type.
- The cabin's `refundable` flag is the source of truth. Don't assume a business fare is refundable.
- A change to a different route counts as a new booking, and the old booking is cancelled under its own fare rules.
- A cabin with `seats` of 0 is sold out. Don't offer or hold it.
- Fares are stored in the departure market's currency. Converted amounts must be labelled "indicative".
- Quote the baggage allowance on the flight. A single checked bag may not weigh more than 32 kg. TripPilot doesn't sell extra baggage.
- Always state refundability and the change fee in plain words, for example: "Non-refundable. Changes cost AED 300 plus any fare difference."
- When the traveller wants flexibility, show the cheapest refundable fare and its price difference from the cheapest non-refundable fare.

### Disruption (`disruption-and-rebooking.md`)

| Situation | Rule |
| - | - |
| Airline cancels the flight | Free rebooking on the same route, or a full refund, on any fare type |
| Airline moves the flight by more than 2 hours | Same as a cancellation |
| Airline moves the flight by 2 hours or less | The booking stands and normal fare rules apply |
| Traveller changes or cancels | Normal fare rules |

- A HELD booking expires 24 hours after it was created. The seat and room are then released.
- Use `cancel_booking` only when the traveller explicitly asks to cancel. State the refund before cancelling and report the refund amount and currency afterwards.
- Hand over to a human consultant for emergencies, compensation or goodwill requests, and charge disputes.

### Hotel cancellation (`hotel-cancellation-policies.md`)

- `free_cancel_days` is the number of days before check-in until which cancellation is free. The deadline is the check-in date minus `free_cancel_days`. Cancelling on or before the deadline refunds the full stay. Cancelling after it, or not showing up, refunds nothing.
- A value of 0 means non-refundable. Say "Non-refundable" clearly before the traveller agrees.
- Always state the deadline as a date, for example: "Free cancellation until 12 March, then non-refundable."
- The stay total is the nightly rate multiplied by the number of nights. Rates include taxes.
- When the traveller asks for free cancellation, only offer hotels with `free_cancel_days` of 1 or more.
- A hotel with `rooms_available` of 0 is fully booked.
- Answer location questions with the `area` field. Don't guess walking times or distances.

### Corporate travel policy (`corporate-travel-policy.md`)

- **Cabin:** `economy` means economy on every flight. `business_over_6h` allows business only when `duration_min` is more than 360. A flight of exactly 360 minutes doesn't qualify.
- **Hotel cap:** the cap is per room per night in the traveller's preferred currency. Convert the hotel rate with `convert_currency` and compare. At or below the cap is within policy.
- **Out of policy:** a business cabin the profile doesn't allow, or a hotel above the cap, needs manager approval. Flag it before holding and offer at least one within-policy alternative. A hold is allowed while the traveller asks for approval, but don't confirm until the traveller says the manager approved it.
- **Confirmation:** never confirm without explicit confirmation in the conversation, such as "Yes, please confirm this booking". Before confirming, restate the flight, dates, cabin, hotel, total, refundability and cancellation deadline.
- **Holds:** tell the traveller the hold expiry time, the total, and the fare and cancellation terms.
- **Preferences:** use `home_airport` as the default origin, mention the seat preference, and prefer the loyalty airline when two options are close. Show prices in the preferred currency with the original currency alongside.
- **Privacy:** only use the profile of the traveller in the conversation.

### Not read yet

- `travel-documents-and-entry.md`

## Agent tools named so far

The Knowledge Base documents and the architecture diagram mention these tool names: `get_traveler_profile`, `search_flights`, `convert_currency`, `hold_booking`, `get_booking`, `cancel_booking` and `search_travel_policies` (Knowledge Base retrieve). The names of the hotel search and booking confirmation tools haven't appeared yet.

## Worked example: the scope scenario against the real data

This maps the flow in [scope.md](scope.md) to the data above, for traveller TRV-01 Alex Sample (DXB, USD, economy, USD 250 cap).

**Flights on a Sunday, DXB → LHR, economy.** All four flights run on Sunday if 7 means Sunday.

| Flight | Economy fare | Stops | Refundable |
| - | - | - | - |
| LS 433 | AED 1720 (cheapest) | 1 | No (change fee AED 400) |
| GH 105 | AED 1980 (cheapest direct) | 0 | No (change fee AED 450) |
| GH 101 | AED 2350 | 0 | No (change fee AED 300) |
| AT 215 | AED 3150 | 0 | **Yes (the only refundable economy fare, change fee 0)** |

**Hotels, central London, 3 nights, within USD 250.** At about 1.27 USD per GBP:

| Hotel | Rate | ≈ USD/night | Policy |
| - | - | - | - |
| Fleet Lane Rooms (3★) | GBP 129 | 163.83 | Within, but non-refundable |
| Thameside Garden Hotel (4★) | GBP 185 | 234.95 | Within, free cancellation 2 days before check-in |
| Docklands Quay (4★, Business district) | GBP 210 | 266.70 | Out of policy |
| The Kingsway Grand (5★) | GBP 395 | 501.65 | Out of policy |

**Recommendation in the scope:** "refundable direct flight + 4-star central London hotel, USD 1,562.60". This matches **AT 215 economy + Thameside Garden Hotel × 3 nights**:

- AT 215: AED 3150 × 0.2723 ≈ USD 857.75
- Thameside Garden: GBP 185 × 3 = GBP 555 × 1.27 ≈ USD 704.85
- Total ≈ **USD 1,562.60**

The exchange rates are inferred from the scope's total. The real rates will come from the `convert_currency` tool and could differ.

**"Free hotel cancellation until 12 March"** fits a check-in on 14 March with Thameside's `free_cancel_days` of 2. 14 March 2027 is a Sunday, which matches the Sunday flight for a Monday meeting.
