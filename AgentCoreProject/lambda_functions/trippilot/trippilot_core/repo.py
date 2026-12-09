"""Data access. DynamoRepo talks to the workshop tables; MemoryRepo backs the unit tests."""
import copy
import json
from decimal import Decimal


class ConflictError(Exception):
    """A conditional write lost: the record changed or was already consumed."""


def plain(v):
    """DynamoDB Decimal back to JSON numbers."""
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def to_ddb(v):
    return json.loads(json.dumps(plain(v)), parse_float=Decimal)


class MemoryRepo:
    def __init__(self, flights, hotels, travelers):
        self.flights = {f["flight_id"]: f for f in flights}
        self.hotels = {h["hotel_id"]: h for h in hotels}
        self.travelers = {t["traveler_id"]: t for t in travelers}
        self.bookings, self.approvals = {}, {}

    def all_flights(self): return list(self.flights.values())
    def all_hotels(self): return list(self.hotels.values())
    def flight(self, fid): return copy.deepcopy(self.flights.get(fid))
    def hotel(self, hid): return copy.deepcopy(self.hotels.get(hid))
    def traveler(self, tid): return copy.deepcopy(self.travelers.get(tid))
    def booking(self, bid): return copy.deepcopy(self.bookings.get(bid))
    def approval(self, aid): return copy.deepcopy(self.approvals.get(aid))

    def put_booking(self, b): self.bookings[b["booking_id"]] = copy.deepcopy(b)
    def put_approval(self, a): self.approvals[a["approval_id"]] = copy.deepcopy(a)

    def update_booking(self, bid, expected_version, fields):
        cur = self.bookings.get(bid)
        if not cur or int(cur.get("version", 1)) != int(expected_version):
            raise ConflictError(f"booking {bid} changed concurrently")
        cur.update(copy.deepcopy(fields))
        cur["version"] = int(expected_version) + 1

    def consume_approval(self, aid, used_at):
        cur = self.approvals.get(aid)
        if not cur or cur.get("status") != "PENDING":
            raise ConflictError(f"approval {aid} was already used")
        cur.update({"status": "USED", "used_at": used_at})


class DynamoRepo:
    def __init__(self, ddb, names: dict):
        t = lambda k: ddb.Table(names[k])  # noqa: E731
        self.f, self.h, self.t, self.b, self.a = (t("flights"), t("hotels"), t("travelers"),
                                                  t("bookings"), t("approvals"))
        self._scan_cache = {}

    def _scan(self, table, key):
        if key not in self._scan_cache:  # inventory is static for the life of a container
            items, kw = [], {}
            while True:
                page = table.scan(**kw)
                items += page.get("Items", [])
                if "LastEvaluatedKey" not in page:
                    break
                kw["ExclusiveStartKey"] = page["LastEvaluatedKey"]
            self._scan_cache[key] = plain(items)
        return copy.deepcopy(self._scan_cache[key])

    def _get(self, table, key, value):
        return plain(table.get_item(Key={key: value}, ConsistentRead=True).get("Item"))

    def all_flights(self): return self._scan(self.f, "flights")
    def all_hotels(self): return self._scan(self.h, "hotels")
    def flight(self, fid): return self._get(self.f, "flight_id", fid)
    def hotel(self, hid): return self._get(self.h, "hotel_id", hid)
    def traveler(self, tid): return self._get(self.t, "traveler_id", tid)
    def booking(self, bid): return self._get(self.b, "booking_id", bid)
    def approval(self, aid): return self._get(self.a, "approval_id", aid)

    def put_booking(self, b): self.b.put_item(Item=to_ddb(b))
    def put_approval(self, a): self.a.put_item(Item=to_ddb(a))

    def update_booking(self, bid, expected_version, fields):
        names = {f"#k{i}": k for i, k in enumerate(fields)}
        values = {f":v{i}": to_ddb(v) for i, v in enumerate(fields.values())}
        sets = ", ".join(f"#k{i} = :v{i}" for i in range(len(fields)))
        try:
            self.b.update_item(
                Key={"booking_id": bid},
                UpdateExpression=f"SET {sets}, #ver = :next",
                ConditionExpression="attribute_exists(booking_id) AND (#ver = :cur OR "
                                    "(attribute_not_exists(#ver) AND :cur = :one))",
                ExpressionAttributeNames={**names, "#ver": "version"},
                ExpressionAttributeValues={**values, ":cur": int(expected_version),
                                           ":next": int(expected_version) + 1, ":one": 1})
        except self.b.meta.client.exceptions.ConditionalCheckFailedException as e:
            raise ConflictError(f"booking {bid} changed concurrently") from e

    def consume_approval(self, aid, used_at):
        try:
            self.a.update_item(Key={"approval_id": aid}, UpdateExpression="SET #s = :used, used_at = :t",
                               ConditionExpression="#s = :pending",
                               ExpressionAttributeNames={"#s": "status"},
                               ExpressionAttributeValues={":used": "USED", ":pending": "PENDING", ":t": used_at})
        except self.a.meta.client.exceptions.ConditionalCheckFailedException as e:
            raise ConflictError(f"approval {aid} was already used") from e
