"""Storage interfaces.

Bookings, approvals and disruption events all live in the bookings table, whose partition key is
`booking_id`. Approvals use `APPROVAL#<booking_id>#<operation>` and events use `DISRUPTION#<booking_id>`,
so no new table is needed.

The Lambda role has GetItem, PutItem and UpdateItem but no TransactWriteItems, so every write is a single
conditional update. `update` checks `expect` atomically and raises ConditionFailed when it doesn't hold.
handler.py provides the DynamoDB version; MemoryStore is for tests and the UI's mock mode.
"""

import copy

MISSING = object()  # in `expect`: the attribute must not exist


class ConditionFailed(Exception):
    pass


class MemoryStore:
    def __init__(self, items=None):
        self._items = {i["booking_id"]: copy.deepcopy(i) for i in (items or [])}

    def get(self, key):
        item = self._items.get(key)
        return copy.deepcopy(item) if item else None

    def put(self, item):
        self._items[item["booking_id"]] = copy.deepcopy(item)

    def update(self, key, changes, expect=None):
        item = self._items.get(key)
        if item is None:
            raise ConditionFailed(f"{key} does not exist")
        for field, value in (expect or {}).items():
            if value is MISSING:
                if field in item:
                    raise ConditionFailed(f"{key}.{field} exists")
            elif item.get(field, MISSING) != value:
                raise ConditionFailed(f"{key}.{field} is not {value!r}")
        item.update(copy.deepcopy(changes))
        return copy.deepcopy(item)


class Catalog:
    """Flights, hotels and travellers as plain dicts. The Lambda builds one from DynamoDB scans."""

    def __init__(self, flights, hotels, travelers):
        self.flights = {f["flight_id"]: f for f in flights}
        self.hotels = {h["hotel_id"]: h for h in hotels}
        self.travelers = {t["traveler_id"]: t for t in travelers}

    def flight(self, flight_id):
        return self.flights.get(str(flight_id))

    def hotel(self, hotel_id):
        return self.hotels.get(str(hotel_id))

    def traveler(self, traveler_id):
        return self.travelers.get(str(traveler_id))
