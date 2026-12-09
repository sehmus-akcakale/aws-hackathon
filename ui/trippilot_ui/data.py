"""Read-only access to travellers, flights, hotels and bookings.

DynamoData reads the workshop tables with GetItem. SeedData reads the seed JSON files and keeps
bookings in memory, for mock mode.
"""

import json
from decimal import Decimal
from pathlib import Path

from .config import PARAMETER_PREFIX, SEED_DIR


def plain(value):
    """DynamoDB returns Decimal; turn it into plain JSON numbers."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


class DynamoData:
    def __init__(self, region: str, session=None):
        import boto3

        session = session or boto3.session.Session(region_name=region)
        self._ssm = session.client("ssm")
        self._ddb = session.resource("dynamodb")
        self._tables = {}

    def _table(self, kind: str):
        if kind not in self._tables:
            name = self._ssm.get_parameter(Name=f"{PARAMETER_PREFIX}/{kind}-table")["Parameter"]["Value"]
            self._tables[kind] = self._ddb.Table(name)
        return self._tables[kind]

    def _get(self, kind: str, key: str, value: str):
        item = self._table(kind).get_item(Key={key: value}).get("Item")
        return plain(item) if item else None

    def get_traveler(self, traveler_id):
        return self._get("travelers", "traveler_id", traveler_id)

    def get_flight(self, flight_id):
        return self._get("flights", "flight_id", flight_id)

    def get_hotel(self, hotel_id):
        return self._get("hotels", "hotel_id", hotel_id)

    def get_booking(self, booking_id):
        return self._get("bookings", "booking_id", booking_id)


class SeedData:
    def __init__(self, seed_dir: Path = SEED_DIR):
        def load(name):
            return json.loads((seed_dir / name).read_text(encoding="utf-8"))

        self.travelers = {t["traveler_id"]: t for t in load("travelers.json")}
        self.flights = {f["flight_id"]: f for f in load("flights.json")}
        self.hotels = {h["hotel_id"]: h for h in load("hotels.json")}
        self.bookings = {}

    def get_traveler(self, traveler_id):
        return self.travelers.get(traveler_id)

    def get_flight(self, flight_id):
        return self.flights.get(flight_id)

    def get_hotel(self, hotel_id):
        return self.hotels.get(hotel_id)

    def get_booking(self, booking_id):
        return self.bookings.get(booking_id)
